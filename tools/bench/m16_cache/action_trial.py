"""Check a combined program and game-data transfer against the original trial image."""
import argparse
from collections import Counter
from functools import partial
import json
from pathlib import Path
import struct

from burst_retention import compare
from compare import LOAD, RECORD, require
from drive_overlap import commands, directory
from opening_programs import match_transfers
from slot_pressure import directory as programs

# The seven exact 1 KiB ranges predicted by action_window.py, in sector order.
HALVES = (621, 1429, 1496, 1712, 1729, 4255, 5587)


def payload(ovl, romd):
    require(programs(ovl)[246] == (14, 6) and programs(ovl)[1286] == (209, 9),
            "Different overlay layout")
    blob = bytearray(ovl[246*2048:252*2048] + ovl[1286*2048:1295*2048])
    for k in HALVES:
        blob.extend(romd[k*1024:(k+1)*1024])
    require(len(blob) == 37888, "Short game data")
    # Private adapter reserves the last KiB for two SH-2 copy stubs and a return.
    blob.extend(bytes(1024))
    for i, result in enumerate((18432, 1)):
        struct.pack_into(">8H2I", blob, 37888+i*32,
                         0x4f22, 0xd103, 0x410b, 9, 0x4f26, 0xd002, 0xb, 9, 0x0601ea50, result)
    struct.pack_into(">2H", blob, 37952, 11, 9)
    return blob


def digest(data):
    value = 1469598103934665603
    for byte in data:
        value = ((value ^ byte)*1099511628211) & ((1 << 64)-1)
    return value


def deliveries(raw, table, field, copied, checksum):
    """Keep the real command intact and account separately for the in-slot copy."""
    result = []
    seen = False
    for line in raw.splitlines():
        row = line.split()
        if row[3] != b"OVL.BIN" or int(row[4]) == 0:
            continue
        at, offset = int(row[0]), int(row[4])
        group, count = table[offset]
        if offset == 246 and at == field:
            require(not seen and int(row[8], 16) == checksum, "Wrong combined bytes")
            seen, count = True, 19
        require(len(row) == 9 and row[1:3] == [b"S", b"read"] and row[7] == b"same"
                and int(row[5]) == count and int(row[6]) == count*2048, "Bad program read")
        require(not (group == 209 and field <= at <= copied), "Double delivery")
        result.append((at, group, "disc"))
    require(seen and field <= copied, "Missing combined command")
    result.append((copied, 209, "bundle"))
    return sorted(result, key=lambda row: row[0])


def verify_fills(ranks, answers, data, step):
    # The adapter logs after the SH-2 copy and the normal fill checker compares
    # the actual destination with the unmodified ROMD bytes.
    hits = Counter()
    for i in range(0, len(ranks), 2*RECORD):
        before = struct.unpack_from(">10I", ranks, i)
        after = struct.unpack_from(">10I", ranks, i+RECORD)
        if before[3] == LOAD and after[8] == 1:
            hits[(after[1], before[2], *before[4:7], before[7] & 0x7ffffff)] += 1
    fills = []
    for line in answers.splitlines():
        row = line.split()
        require(row[5] == b"same", "Bad game-data fill")
        fills.append(tuple(map(int, row[:5])))
    served = []
    for field, update, half, dest in data:
        require(step <= update < step+8 and half in HALVES, "Unexpected package key")
        key = (half//2, half%2*1024, 1024)
        hit = (field, update, *key, dest)
        require(hits[hit] > 0, "No corresponding cache return")
        hits[hit] -= 1
        index = next((i for i, (lo, hi, *args) in enumerate(fills)
                      if lo <= field <= hi and tuple(args) == key), None)
        require(index is not None, "Missing verified answer")
        fills.pop(index)
        served.append(half)
    return served


def audit(read, keep, loader, table, fields, log, *, files, checksum):
    marks = [line.split() for line in read("action164.tsv").splitlines()]
    def one(tag):
        row, = [v for v in marks if v[0] == tag]
        return tuple(map(int, row[1:]))
    arm, step, home, cap, slot = one(b"arm")
    field, n, dst, size = one(b"read")
    start, n2, target = one(b"start209")
    copied, n3, dest = one(b"end209")
    require(step == n == n2 == n3 and 6 <= step <= 3993 and 0 <= slot < 4
            and fields[step-1] <= arm <= field <= start <= copied <= fields[step+7]
            and home == dst and target == dest and cap >= size == 38912
            and (target+18432 <= home or home+cap <= target), "Invalid slot transfer")
    data = [tuple(map(int, v[1:])) for v in marks if v[0] == b"data"]
    require(len(marks) == 4+len(data) and data and
            all(field <= v[0] < fields[step+7] for v in data), "Invalid data deliveries")
    served = verify_fills(read("ranks.bin"), read("answers.tsv"), data, step)
    events = match_transfers(keep, deliveries(loader, table, field, copied, checksum))
    index, = [i for i, e in enumerate(events) if e.source == "bundle"]
    require(index >= 2 and [(e.step, e.group) for e in events[index-2:index+1]] ==
            [(step, 207), (step, 14), (step, 209)], "Unexpected trigger")
    lookups = [row for line in keep.splitlines() if
               (row := line.split(b"\t"))[2:4] == [b"load", b"0"]]
    head, = [r for r in lookups if int(r[1]) == step and int(r[4]) == 14]
    require((int(head[0]), int(head[5]), int(head[6])) == (arm, home, cap), "Bad head address")
    second, = [r for r in lookups if int(r[1]) == step and int(r[4]) == 209]
    owner = list(map(int, second[16].split()[slot].split(b":")))
    require(owner[:2] == [14, home] and int(second[5]) == dest and int(second[6]) >= 18432
            and field <= int(second[0]) <= start, "Wrong second destination or source owner")
    for r in lookups:
        if field <= int(r[0]) <= max(copied, max(v[0] for v in data)):
            address, length = map(int, r[5:7])
            require(address+length <= home or address >= home+cap, "Source slot reused")
    base, = [a for a, b, name in files if name == "OVL.BIN"]
    with log.open(encoding="ascii") as stream:
        intervals = list(commands(stream, files, fields[5]))
    (begin, end), = [(a, b) for a, b, kind, key in intervals if key == (base+246, 19)
                     and not kind.startswith("cut") and arm <= a <= b <= field]
    require(not any(address == base+1286 and begin <= a <= copied
                    for a, _, _, (address, _) in intervals), "Separate program command")
    return events, dict(step=step-1, first=begin, last=end, command_fields=end-begin,
                        served=served, head_bytes=cap, program_copy_fields=copied-start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--logs", nargs=2, type=Path, required=True)
    parser.add_argument("--origin", type=int, choices=(39600, 3948, 35000, 8240), default=39600)
    parser.add_argument("--full-blocks", action="store_true",
                        help="Verify two program reads carrying complete cache blocks")
    args = parser.parse_args()
    with args.image.open("rb") as stream:
        files = directory(stream)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            stream.seek((a-150)*2048)
            return stream.read((b-a)*2048)
        ovl = get("OVL.BIN")
        romd = get("ROMD.BIN")
    if args.full_blocks:
        import action_blocks
        check = partial(action_blocks.audit, files=files, ovl=ovl, romd=romd)
    else:
        check = partial(audit, files=files, checksum=digest(payload(ovl, romd)))
    step = {39600: 845, 3948: 1259, 35000: 516, 8240: 987}[args.origin]
    result = compare(lambda n: (args.control/n).read_bytes(), lambda n: (args.trial/n).read_bytes(),
                     args.logs, files, programs(ovl), None, args.origin, step, package_audit=check)
    require(result["package"]["step"] == step, "Wrong action window")
    print(json.dumps(result, indent=2))
