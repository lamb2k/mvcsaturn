"""Cross-check closed ladder fatal logs against the actual Ymir high RAM dumps.

Use symbols for the disc under test. The caller pins the image and symbols.
No inference about which overlay instructions executed follows from residency.
"""
from pathlib import Path
import struct

from ladder_fatal import decode
from ladder_controls import report as controls


def symbols(lines):
    required = ("sat_dbg", "sat_cpu", "RAMB", "sat_ovl", "sat_ovl_res",
                "sat_ovl_opx", "sat_ovl_used", "ovl_sbase", "ovl_ssz",
                "sat_ovl_req", "sat_ovl_g", "sat_ovl_rd", "sat_ovl_ok", "sat_romd",
                "sat_opxd", "sat_opxm_n", "cur", "in_irq", "ovl_dep", "ovl_act")
    result = {}
    for line in lines:
        fields = line.split()
        if len(fields) != 3 or not fields[-1].startswith("_"):
            continue
        key = fields[-1][1:]
        if key not in required:
            continue
        addr = int(fields[0], 16)
        # Context depths and slot counts are packed byte arrays.
        alignment = 1 if key in ("ovl_dep", "ovl_act") else 4
        if key in result or addr % alignment or not 0x06000000 <= addr < 0x06100000:
            raise ValueError("unexpected symbol " + key)
        result[key] = addr - 0x06000000
    if required_missing := set(required) - result.keys():
        raise ValueError("missing " + ", ".join(sorted(required_missing)))
    if len(set(result.values())) != len(result):
        raise ValueError("overlapping symbols")
    return result


def contexts(cur, irq, depths, counts, groups):
    """See mvc_ovl_call in rt.c. Suspended tasks also hold references."""
    tasks = 16
    slots = len(groups)
    if (not -1 <= cur < tasks or irq not in (0, 1) or not slots
            or len(depths) != tasks + 2 or len(counts) != len(depths) * slots):
        raise ValueError("invalid scheduler or overlay dimensions")
    ctx = tasks if irq else (cur if cur >= 0 else tasks + 1)
    held = {}
    for i, depth in enumerate(depths):
        row = counts[i*slots:(i+1)*slots]
        if sum(row) != depth:
            raise ValueError(f"overlay depth mismatch for context {i}")
        if depth:
            entries = []
            for slot, count in enumerate(row):
                if count:
                    if groups[slot] == 0xffff:
                        raise ValueError("active reference to empty overlay slot")
                    entries.append(dict(slot=slot, group=groups[slot], count=count))
            held[i] = entries
    return dict(task=cur, irq=bool(irq), context=ctx, held=held,
                current_depth=depths[ctx], current=held.get(ctx, []))


def snapshot(data, line, offsets, slots):
    if len(data) != 1 << 20 or not 1 <= slots <= 64:
        raise ValueError("invalid dump size or slot count")

    spans = []

    def read(name, fmt):
        pos = offsets[name]
        end = pos + struct.calcsize(">" + fmt)
        if pos < 0 or end > len(data):
            raise ValueError("symbol out of range " + name)
        if any(pos < b and a < end for a, b in spans):
            raise ValueError("overlapping symbol span " + name)
        spans.append((pos, end))
        return struct.unpack_from(">" + fmt, data, pos)

    debug = read("sat_dbg", "30I")
    values = tuple(int(s, 16) for s in line.split())
    if (len(values) != 35 or debug != values[5:] or debug[0] != 0x4d564353
            or not debug[6]):
        raise ValueError("debug capture differs from high RAM")
    ram = read("RAMB", "65536s")[0]
    cpu = read("sat_cpu", "21I")
    regs = dict(zip([f"d{i}" for i in range(8)] + [f"a{i}" for i in range(8)], cpu[:16]))
    ovl = read("sat_ovl", "12I")
    groups = read("sat_ovl_res", f"{slots}H")
    usage = read("sat_ovl_used", f"{slots}I")
    bases = read("ovl_sbase", f"{slots}I")
    sizes = read("ovl_ssz", f"{slots}I")
    opx = read("sat_ovl_opx", f"{slots}I")
    scheduler = contexts(read("cur", "i")[0], read("in_irq", "I")[0],
                         read("ovl_dep", "18B"), read("ovl_act", f"{18*slots}B"), groups)
    opxd = read("sat_opxd", "4I")
    resident = []
    for i, group in enumerate(groups):
        if group == 0xffff:
            continue
        start, size, table = bases[i], sizes[i], opx[i]
        resident.append(dict(slot=i, group=group, last_used=usage[i], base=start,
                             size=size, opx=table, opx_inside=not table or start <= table < start + size))
    return dict(field=values[0], ticks=debug[28], raw_counter=int.from_bytes(ram[0x448a:0x448c], "big"),
                mode=int.from_bytes(ram[0x4104:0x4106], "big"), won=ram[0x4081], stage=ram[0x4113],
                code=debug[6], detail=debug[7], nofn=debug[11], opx_miss=debug[12],
                dispatch_site=debug[21], regs=regs, loads=ovl[2], failures=ovl[4],
                depth=ovl[8], peak_depth=ovl[7], resident=resident,
                romd_failures=read("sat_romd", "16I")[4], scheduler=scheduler,
                opx_miss_count=read("sat_opxm_n", "I")[0], opx_loads=opxd[0],
                opx_failures=opxd[1], opx_last_piece=opxd[2] if opxd[0] else None,
                transfer={key: read("sat_ovl_" + key, "I")[0] for key in ("req", "g", "rd", "ok")})


def inspect(folder, sym, slots):
    check = controls(folder)
    exit_file = folder.parent / (folder.name + ".exit")
    if not check["closed"] or int(exit_file.read_text()) != 1:
        raise ValueError("open or nonfatal route")
    lines = (folder / "fatal.tsv").read_text().splitlines()
    result = decode(lines, check["through_field"])
    offsets = symbols(sym.read_text().splitlines())
    for tag, prefix in (("first", "fatal"), ("stopped", "stopped")):
        line = lines[int(tag == "stopped")]
        dump = (folder / (prefix + ".wram-high")).read_bytes()
        result[tag].update(snapshot(dump, line, offsets, slots))
    return result


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("sym", type=Path)
    parser.add_argument("--slots", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(inspect(args.folder, args.sym, args.slots)))
