"""Audit indexed MvC dispatch in a full lift against an independent reference map.

Pass the corrected map directory, original ops.bin and complete build code folder.
--disc checks extracted OPX.BIN and OVL.BIN from that same build. Add --symbols
with matching nm output to check cartridge dispatch and Classic P1 thunks.
This cannot prove native execution or other indirect calls.
"""
import argparse
import json
from pathlib import Path
import re
import struct

import lift_tables


def decode(ops, pc, tables):
    """Indexed JMP/JSR, signed brief PC displacement, word register index."""
    if pc < 0 or pc + 4 > len(ops) or ops[pc:pc+2] not in (b"\x4e\xfb", b"\x4e\xbb"):
        raise ValueError(f"expected PC-relative dispatch at {pc:#x}")
    index, delta = struct.unpack_from(">Bb", ops, pc+2)
    base = pc + 2 + delta
    if index & 0x8f or base < 0 or base & 1 or not tables.get(base):
        raise ValueError(f"bad index or table at {pc:#x}")
    targets = tables[base]
    if base + 2 * len(targets) > len(ops):
        raise ValueError("truncated table")
    words = struct.unpack_from(f">{len(targets)}h", ops, base)
    if [base + x for x in words] == targets:
        return index >> 4, base, dict(zip(words, targets)), len(words)*2

    # The other form seen in mvscur1 is a sequence of four-byte branch slots.
    # BRA.B + NOP and BRA.W both use slot PC + 2 as the displacement origin.
    cases = {}
    for i, target in enumerate(targets):
        addr = base + i*4
        if addr + 4 > len(ops) or ops[addr] != 0x60:
            raise ValueError(f"wrong table data at {base:#x}")
        displacement, = struct.unpack_from("b", ops, addr+1)
        if not displacement:
            displacement, = struct.unpack_from(">h", ops, addr+2)
        elif ops[addr+2:addr+4] != b"\x4e\x71":
            raise ValueError(f"missing branch padding at {addr:#x}")
        if addr + 2 + displacement != target:
            raise ValueError(f"wrong branch at {addr:#x}")
        cases[4*i] = target
    return index >> 4, base, cases, 0


def ranges(data, ops):
    if len(data) < 4:
        raise ValueError("missing OPX header")
    count, = struct.unpack_from(">I", data)
    end = 4 + 12*count
    if not count or end > len(data):
        raise ValueError("invalid OPX directory")
    result = []
    for i in range(count):
        start, size, pos = struct.unpack_from(">III", data, 4 + 12*i)
        if (not size or pos < end or (pos ^ start) & 1 or pos + size > len(data)
                or start + size > len(ops) or (result and start < result[-1][1])):
            raise ValueError(f"invalid OPX extent at {start:#x}")
        if data[pos:pos+size] != ops[start:start+size]:
            raise ValueError(f"wrong OPX bytes at {start:#x}")
        result.append((start, start+size))
        end = pos + size
    return result


def group_ranges(data, ops, count):
    if (not 0 < count <= 511 or len(data) < 4096 or data[:4] != b"OVLE"
            or int.from_bytes(data[4:8], "big") != count):
        raise ValueError("invalid overlay directory")
    result = {}
    prev = 4096
    for group in range(count):
        sector, size = struct.unpack_from(">II", data, 8 + group*8)
        start = sector*2048
        if start < prev or size < 8 or start + size > len(data):
            raise ValueError(f"invalid extent for group {group}")
        prev = start + ((size+2047) & ~2047)
        if prev > len(data):
            raise ValueError(f"short sector for group {group}")
        body = data[start:start+size]
        code, reloc, offset = struct.unpack_from(">HHI", body, size-8)
        end = (code + 2*reloc + 3) & ~3
        if not code or code % 4 or end > size-8 or (offset or size-8) != end:
            raise ValueError(f"invalid footer for group {group}")
        result[group] = ranges(body[offset:-8], ops) if offset else []
    return result


def audit(cfg, ops, sources, locations=None):
    tables = {int(k, 16): v for k, v in cfg["tables"].items()}
    expected = {}
    for key, length in cfg["seen"].items():
        pc = int(key, 16)
        if ops[pc:pc+2] in (b"\x4e\xfb", b"\x4e\xbb"):
            if length != 4:
                raise ValueError(f"wrong instruction length at {pc:#x}")
            expected[pc] = decode(ops, pc, tables)
    if not expected:
        raise ValueError("no indexed dispatch sites")
    seen = set()
    used = set()
    total = words = resident = owned = 0
    for group, text in sources:
        for m in re.finditer(r"default:BADJUMP\(0x([0-9a-f]+)\);", text):
            pc = int(m[1], 16)
            if pc not in expected:
                raise ValueError(f"unexpected dispatch at {pc:#x}")
            reg, base, cases, size = expected[pc]
            chunk = text[text.rfind("switch(", 0, m.start()):m.end()]
            if not chunk.startswith("switch((s16)d%d){" % reg):
                raise ValueError(f"wrong register at {pc:#x}")
            lift_tables.switches(chunk, {pc: cases})
            endings = (r"f_[0-9a-f]+\(\);break;" if ops[pc+1] == 0xbb
                       else r"goto L[0-9a-f]+;|f_[0-9a-f]+\(\);return;")
            if len(re.findall(endings, chunk)) != len(cases):
                raise ValueError(f"wrong call or jump at {pc:#x}")
            if not size:
                for offset in cases:
                    if f"case {offset}:P(0x{base+offset:x}u);" not in chunk:
                        raise ValueError(f"wrong slot PC at {pc:#x}")
            elif locations is not None:
                def contains(key):
                    return any(lo <= base and base+size <= hi for lo, hi in locations[key])
                if group is not None and contains(group):
                    owned += 1
                elif contains(None):
                    resident += 1
                else:
                    raise ValueError(f"unavailable table {base:#x} in group {group}")
            seen.add(pc)
            used.add(base)
            total += 1
            words += int(size != 0)
    if expected.keys() - seen:
        raise ValueError(f"missing dispatch at {min(expected.keys() - seen):#x}")
    return dict(sites=len(seen), switches=total, word=words, branch=total-words,
                tables=len(used), other_tables=len(tables)-len(used),
                resident=resident, own_group=owned)


def full_lift(code, count):
    # Follow the actual list, skipping unlinked leftovers from prior tags.
    for record in (code / "sh2/objs.txt").read_text().splitlines():
        name = record.replace("\\", "/")
        if name.endswith("/sh2/dispatch.o"):
            continue
        match = re.search(r"/sh2/(c\d+)/o\.o$", name)
        if not match:
            raise ValueError(f"invalid object name {record}")
        yield None, (code / "sh2" / match[1] / "lifted_mem.c").read_text()
    for group in range(count):
        yield group, (code / "ovl/g" / f"c{group}" / "lifted_mem.c").read_text()


def check_bodies(sources):
    """Require real bodies for switch calls, and a local label for each goto."""
    targets = set()
    defined = set()
    empty = set()
    called = set()
    occurrences = 0
    labels = 0
    for _, text in sources:
        parts = re.split(r"\bvoid f_([a-f0-9]+)\(void\)\{", text)
        for addr, body in zip(parts[1::2], parts[2::2]):
            defined.add(int(addr, 16))
            # Some extra roots emit only the flag declarations. A dispatch
            # symbol for such a root says nothing about executable coverage.
            if re.match(r"\s*(?:int fz=0,fn=0,fc=0,fv=0,fx=0;)?\s*\}", body):
                empty.add(int(addr, 16))
            called.update(int(x, 16) for x in re.findall(r"\bf_([0-9a-f]+)\(\);", body))
            jumps = set(re.findall(r"goto L([a-f0-9]+);", body))
            absent = jumps - set(re.findall(r"\bL([a-f0-9]+):", body))
            if absent:
                raise ValueError(f"missing local label in {addr}: {min(absent)}")
            labels += len(jumps)
            for match in re.finditer(r"default:BADJUMP\(0x[0-9a-f]+\);", body):
                start = body.rfind("switch(", 0, match.start())
                if start == -1:
                    raise ValueError(f"missing switch in {addr}")
                targets.update(int(x, 16) for x in re.findall(
                    r"f_([0-9a-f]+)\(\);", body[start:match.start()]))
                occurrences += 1
    if not occurrences or not defined:
        raise ValueError("missing generated bodies")
    if targets - defined:
        raise ValueError(f"missing switch target {min(targets - defined):#x}")
    if empty & targets:
        raise ValueError(f"empty switch target {min(empty & targets):#x}")
    return defined, dict(calls=len(targets), local_labels=labels, bodies=len(defined),
                         body_switches=occurrences, empty_roots=len(empty),
                         other_calls_to_empty=sorted(hex(x) for x in empty & called))


def empty_fetches(sources, cfg, targets, captures):
    """Locate generated fallthroughs to empty roots, then screen each recording.

    mc_tap also sees operands, indexed data and prefetch. Even a complete
    set of words within one recording is only a lead for an execution trace.
    """
    targets = {int(addr, 16) for addr in targets}
    edges = set()
    for _, text in sources:
        parts = re.split(r"\bvoid f_([a-f0-9]+)\(void\)\{", text)
        for name, body in zip(parts[1::2], parts[2::2]):
            caller = int(name, 16)
            for call in re.finditer(r"\bf_([a-f0-9]+)\(\);", body):
                dest = int(call[1], 16)
                if dest not in targets:
                    continue
                marks = re.findall(r"\bP\(0x([a-f0-9]+)u\);", body[:call.start()])
                if not marks or not body.startswith("return;}", call.end()):
                    raise ValueError(f"unclassified call to empty root {dest:#x}")
                last = int(marks[-1], 16)
                length = cfg["seen"].get(f"{last:x}")
                if (type(length) is not int or length not in (2, 4, 6, 8, 10)
                        or last + length != dest or (last | caller) & 1
                        or max(caller, dest) >= 0x200000):
                    raise ValueError(f"invalid fallthrough at {last:#x} to {dest:#x}")
                edges.add((caller, last, dest))
    if {dest for _, _, dest in edges} != targets:
        raise ValueError("missing caller for empty root")

    counts = {edge: 0 for edge in sorted(edges)}
    files = set()
    for path in captures:
        path = path.resolve(strict=True)
        if path in files:
            raise ValueError(f"repeated fetch map {path}")
        files.add(path)
        if path.stat().st_size != 131072:
            raise ValueError(f"invalid fetch map size {path}")
        data = path.read_bytes()
        if len(data) != 131072 or not any(data):
            raise ValueError(f"invalid fetch map {path}")
        for caller, last, dest in counts:
            words = (caller, *range(last, dest + 2, 2))
            if all(data[pc // 16] & (1 << (pc // 2 % 8)) for pc in words):
                counts[caller, last, dest] += 1
    if not files:
        raise ValueError("missing fetch maps")
    return dict(recordings=len(files), edges=[
        dict(caller=hex(a), last=hex(b), empty=hex(c), co_fetched=n)
        for (a, b, c), n in counts.items()])


def check_thunks(cart, overlay, symbols, groups):
    """Follow four-byte cartridge thunks and verify the linked routing tables.

    This checks the Classic P1 layout. It does not interpret the code after
    entering the overlay or model residency, runtime relocation or eviction.
    """
    names = {}
    for addr, name in re.findall(r"(?m)^([0-9a-fA-F]+) \w (_(?:mvc_thk\d+|mvc_ovl_\w+|f_[0-9a-f]+))$",
                                 symbols):
        if name in names:
            raise ValueError(f"ambiguous {name}")
        names[name] = int(addr, 16)

    def read(name, fmt):
        size = struct.calcsize(">" + fmt)
        pos = names.get(name, 0) - 0x02400000
        if pos < 0 or pos + size > len(cart):
            raise ValueError(f"missing or non-cart symbol {name}")
        return struct.unpack_from(">" + fmt, cart, pos)

    count = len(groups)
    if (not count or overlay[:4] != b"OVLE" or len(overlay) < 4096 or
            int.from_bytes(overlay[4:8], "big") != count or
            read("_mvc_ovl_ng", "I") != (count,)):
        raise ValueError("wrong group count")
    index = [0]
    functions = []
    offsets = []
    for n, group in enumerate(groups):
        sector, size = struct.unpack_from(">II", overlay, 8 + 8*n)
        end = sector*2048 + size
        if sector < 2 or not 8 <= size <= group["need"] or end > len(overlay):
            raise ValueError(f"bad group size {n}")
        code, = struct.unpack_from(">H", overlay, end-8)
        if (not code or code > size-8 or len(group["funcs"]) != len(group["offs"])
                or any(i % 2 or not 0 <= i < code for i in group["offs"])):
            raise ValueError(f"bad code offset in group {n}")
        if group.get("type") != "hot":
            offsets.extend(group["offs"])
            functions.extend(group["funcs"])
        index.append(len(functions))
    length = len(functions)
    if not length or len(set(functions)) != length:
        raise ValueError("invalid function set")
    for field, fmt, values in (
        ("nfn", "I", [length]), ("gst", "H", index), ("off", "H", offsets),
        ("gkind", "B", [g.get("kind", 2) for g in groups]),
        ("gneed16", "H", [(g["need"]+15)//16 for g in groups]),
    ):
        if read("_mvc_ovl_" + field, f"{len(values)}{fmt}") != tuple(values):
            raise ValueError(f"wrong overlay {field}")
    for base in range(0, length, 128):
        name = f"_mvc_thk{base}"
        shared = read(name, "5H2xH2xI")
        if shared != (0x9004, 0x340c, 0xd102, 0x412b, 0x0009, base+64,
                      names.get("_mvc_ovl_call")):
            raise ValueError(f"bad shared thunk {base}")
        for j, key in enumerate(functions[base:base+128]):
            symbol = f"_f_{key:x}"
            branch, slot = read(symbol, "HH")
            distance = names[name] - names[symbol] - 4
            if (distance < 0 or distance > 508 or distance % 4 or
                    branch != 0xa000 + distance//2 or slot != 0xe400 + ((j-64) & 255)):
                raise ValueError(f"bad thunk {symbol}")
    return length


def checked_reference(reference, code, ops):
    """Keep the candidate's metadata from becoming its own oracle."""
    if reference.samefile(code):
        raise ValueError("use a separate reference map")
    for directory in (reference, code):
        lift_tables.check_map(directory, ops)
    cfg = json.loads((reference / "cfg_dyn.json").read_bytes())
    candidate = json.loads((code / "cfg_dyn.json").read_bytes())
    for key in ("tables", "seen"):
        if candidate[key] != cfg[key]:
            raise ValueError(f"candidate differs from reference in {key}")
    return cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="complete corrected map folder")
    parser.add_argument("ops", type=Path)
    parser.add_argument("code", type=Path)
    parser.add_argument("--disc", type=Path)
    parser.add_argument("--symbols", type=Path)
    parser.add_argument("--fetch-map", type=Path, action="append",
                        help="mc_tap.lua fetch.bin for empty-root triage, repeat per recording")
    args = parser.parse_args()
    if args.symbols and not args.disc:
        parser.error("--symbols requires --disc")
    ops = args.ops.read_bytes()
    cfg = checked_reference(args.reference, args.code, ops)
    groups = json.loads((args.code / "ovl/groups.json").read_bytes())["groups"]
    count = len(groups)
    locations = None
    if args.disc:
        overlay = (args.disc / "OVL.BIN").read_bytes()
        locations = group_ranges(overlay, ops, count)
        locations[None] = ranges((args.disc / "OPX.BIN").read_bytes(), ops)
    report = audit(cfg, ops, full_lift(args.code, count), locations)
    defined, bodies = check_bodies(full_lift(args.code, count))
    if bodies["body_switches"] != report["switches"] or not defined.issuperset(lift_tables.SPLITS):
        raise ValueError("missing switch or split function body")
    report.update(bodies)
    if args.fetch_map:
        report["empty_fetches"] = empty_fetches(
            full_lift(args.code, count), cfg, bodies["other_calls_to_empty"], args.fetch_map)
    if args.symbols:
        import check_disc_dispatch
        cart = (args.disc / "CART.BIN").read_bytes()
        symbols = args.symbols.read_text()
        stubs = {int(k, 16) for k in (args.code / "sh2/stubs.txt").read_text().split()}
        report["dispatch"] = check_disc_dispatch.check(cart, symbols, defined, forbidden=stubs)
        if report["dispatch"] != len(defined):
            raise ValueError("unexpected dispatch destinations")
        report["thunks"] = check_thunks(cart, overlay, symbols, groups)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
