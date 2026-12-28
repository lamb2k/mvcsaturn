"""Runtime 77 regression checks for MvC-generated code, before linking."""
import hashlib
import json
import re
import shutil
import struct
from pathlib import Path

# Word table -> (entry count including duplicates, dispatch instruction).
TABLES = {
    0x10ece: (3, 0x10eca), 0x27ba2: (5, 0x27b9c), 0x2e630: (7, 0x2e62c),
    0x3ff68: (3, 0x3ff64), 0x6ca60: (17, 0x6ca5c), 0x70428: (4, 0x70424),
    0xa17aa: (4, 0xa17a6), 0xced12: (8, 0xced0c), 0xd011e: (7, 0xd0118),
}
# Runtime 77 split functions and nearest pre-existing placements (newfuncs.py).
SPLITS = {0x28810: 0x287a2, 0x28824: 0x287a2, 0x3165e: 0x31658, 0x6f7a0: 0x6f78c}
MAP_FILES = ("cfg_dyn.json", "dynroots.txt", "flagin_dyn_n.json", "fn_cur.txt",
             "mask.txt", "roots_auto.txt", "split_dyn_n.json", "table_cuts.json")


def copy_map(source, out):
    # Never combine old and new cuts, splits, roots and flags.
    if any((out / key).exists() for key in MAP_FILES):
        if not all((out / key).is_file() for key in MAP_FILES):
            raise ValueError("incomplete lift map, use a fresh output directory")
        return
    for key in MAP_FILES:
        shutil.copyfile(source / key, out / key)


def check_map(out, ops):
    tables = json.loads((out / "cfg_dyn.json").read_bytes())["tables"]
    cuts = json.loads((out / "table_cuts.json").read_bytes())
    split = set(json.loads((out / "split_dyn_n.json").read_bytes()))
    expected = {}
    bad = []
    for base, (count, pc) in TABLES.items():
        offsets = struct.unpack_from(f">{count}h", ops, base)
        key = f"{base:x}"
        if (tables.get(key) != [base + x for x in offsets]
                or cuts.get(key, count) != count):
            bad.append(key)
        expected[pc] = {x: base + x for x in offsets}
    if bad or not split.issuperset(SPLITS):
        raise ValueError(f"stale MvC lift map, tables {bad}, missing splits "
                         f"{sorted(hex(x) for x in SPLITS.keys() - split)}. "
                         "Use the complete Runtime 77 map and rebuild with SKIP=0.")
    return expected


def place_splits(work, resident, spec, sizes):
    """Extend old full-game lists privately. Preserve explicit placements and subsets."""
    res = Path(resident).read_text().split()
    groups = json.loads(Path(spec).read_bytes())
    estimates = json.loads(Path(sizes).read_bytes())
    where = {int(x, 16): items for items in [res] + [g["funcs"] for g in groups["groups"]]
             for x in items}
    changed = False
    for addr, neighbor in SPLITS.items():
        if addr not in where and neighbor in where:
            where[addr] = where[neighbor]
            where[addr].append(f"{addr:x}")
            changed = True
        if addr in where and where[addr] is not res and f"{addr:x}" not in estimates:
            estimates[f"{addr:x}"] = [256, 256]  # grouping estimate from newfuncs.py
            changed = True
    if not changed:
        return resident, spec, sizes
    paths = []
    for name, data in (("res.txt", " ".join(res)), ("spec.json", json.dumps(groups)),
                       ("sizes.json", json.dumps(estimates))):
        path = work / ("runtime77_" + name)
        path.write_text(data)
        paths.append(str(path))
    return tuple(paths)


def switches(text, expected):
    """Check the generated switch itself. The lifter emits one case per distinct offset."""
    seen = set()
    for match in re.finditer(r"default:BADJUMP\(0x([0-9a-f]+)\);", text):
        pc = int(match[1], 16)
        if pc not in expected:
            continue
        start = text.rfind("switch(", 0, match.start())
        body = text[start:match.start()]
        parts = re.split(r"\bcase (-?\d+):", body)
        cases = {}
        for idx in range(1, len(parts), 2):
            off = int(parts[idx])
            targets = re.findall(r"(?:goto L|f_)([0-9a-f]+)\b", parts[idx + 1])
            if len(targets) != 1 or off in cases:
                raise ValueError(f"ambiguous lift case at {pc:#x}")
            cases[off] = int(targets[0], 16)
        if start < 0 or "}" in body or cases != expected[pc]:
            raise ValueError(f"stale lift switch at {pc:#x}, rebuild with SKIP=0")
        seen.add(pc)
    return seen


def verify(out, objects, overlay, expected, reuse):
    """Bind the checked sources to actual link inputs, including renamed overlay objects."""
    files = [out / name for name in MAP_FILES] + [out / "sh2" / "dispatch.c"]
    files.extend(objects)
    if overlay:
        index = out / "ovl" / "groups.json"
        files.append(index)
        for n, _ in enumerate(json.loads(index.read_bytes())["groups"]):
            files.append(index.parent / "g" / f"c{n}" / "g.o")
    seen = set()
    defined = set()
    for obj in list(files):
        if obj.name in ("o.o", "g.o"):
            source = obj.with_name("lifted_mem.c")
            text = source.read_text()
            seen.update(switches(text, expected))
            defined.update(int(x, 16) for x in re.findall(r"\bvoid f_([a-f0-9]+)\(void\)\{", text))
            files.append(source)
    # Small standalone probe lists can omit entire groups.
    if overlay and seen != expected.keys():
        raise ValueError(f"missing MvC switches {sorted(hex(x) for x in expected.keys() - seen)}")
    if overlay and not defined.issuperset(SPLITS):
        raise ValueError(f"missing lift bodies {sorted(hex(x) for x in SPLITS.keys() - defined)}")
    digests = [(p.relative_to(out).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
               for p in files]
    digest = hashlib.sha256(json.dumps(digests).encode()).hexdigest()
    receipt = out / "lift_tables.sha256"
    if reuse:
        if not receipt.is_file() or receipt.read_text().strip() != digest:
            raise ValueError("unverified or changed lift objects, rebuild with SKIP=0")
    else:
        receipt.write_text(digest + "\n")
    return digest
