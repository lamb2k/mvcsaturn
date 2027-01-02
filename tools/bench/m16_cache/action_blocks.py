"""Verify a pair of expanded program reads carrying the original ROMD blocks."""
from collections import Counter
import struct

from action_trial import digest
from compare import LOAD, RECORD, require
from drive_overlap import commands
from opening_programs import match_transfers

# Keep each original four-sector block intact, including its own checksum.
BLOCKS = (3996, 4788, 4812, 4500, 7268, 8888, 4408)
GROUPS = {14: (246, 6), 209: (1286, 9)}
SECTOR = 2048


def layout(capacity):
    split = 5 if capacity >= 53248 else 3
    return {14: BLOCKS[:split], 209: BLOCKS[split:]}


def payload(ovl, romd, group, blocks):
    start, sectors = GROUPS[group]
    raw = bytearray(ovl[start*SECTOR:(start+sectors)*SECTOR])
    stub = len(raw)-256
    size = struct.unpack_from(">H", ovl, 14+8*group)[0]
    require(len(raw) == sectors*SECTOR and 16 <= size <= stub and not any(raw[stub:]),
            "No unused program padding")
    struct.pack_into(">8H2I", raw, stub, 0x4f22, 0xd103, 0x410b, 9, 0x4f26, 0xd002,
                     0xb, 9, 0x0601ea50, 8192)
    for at in blocks:
        block = romd[at*SECTOR:(at+4)*SECTOR]
        require(len(block) == 8192, "Incomplete block")
        raw.extend(block)
    return raw


def programs(loader, table, expanded):
    transfers = []
    pending = dict(expanded)
    for line in loader.splitlines():
        row = line.split()
        if row[3] != b"OVL.BIN" or int(row[4]) == 0:
            continue
        field, sector = int(row[0]), int(row[4])
        g, count = table[sector]
        if (field, g) in pending:
            count, checksum = pending.pop((field, g))
            require(int(row[8], 16) == checksum, "Expanded read digest mismatch")
        require(len(row) == 9 and row[1:3] == [b"S", b"read"] and row[7] == b"same"
                and int(row[5]) == count and int(row[6]) == count*SECTOR, "Incorrect transfer")
        transfers.append((field, g, "disc"))
    require(not pending, "Missing expanded read")
    return transfers


def block_returns(read, copies, romd):
    # Copies feed the original block reader. These are still cache misses.
    raw = read("ranks.bin")
    misses = Counter()
    for i in range(0, len(raw), 2*RECORD):
        before = struct.unpack_from(">10I", raw, i)
        after = struct.unpack_from(">10I", raw, i+RECORD)
        if before[3] == LOAD and after[8] == 0:
            misses[(before[2], *before[4:7])] += 1
    answers = []
    for line in read("answers.tsv").splitlines():
        x = line.split()
        require(x[5] == b"same", "Unverified game data")
        answers.append(tuple(map(int, x[:5])))
    result = []
    for first, last, step, block in copies:
        tag = struct.unpack_from(">H", romd, block*SECTOR+8)[0]
        key = (tag & 0xfff)-1
        index = next((i for i, (a, b, sector, off, n) in enumerate(answers)
                      if sector == key and a <= first <= last <= b and misses[step, key, off, n]), None)
        require(index is not None, "Unverified block copy")
        _, _, _, off, n = answers.pop(index)
        misses[step, key, off, n] -= 1
        result.append(key)
    return result


def audit(read, keep, loader, table, fields, log, *, files, ovl, romd):
    rows = [line.split() for line in read("action166.tsv").splitlines()]
    require(rows and all(row[0] in (b"arm", b"read", b"begin", b"end") for row in rows),
            "Bad adapter log")
    arms = [tuple(map(int, r[1:])) for r in rows if r[0] == b"arm"]
    require([x[2] for x in arms] == [14, 209], "Expected two program loads")
    step = arms[0][1]
    plan = layout(arms[0][4])
    require(6 <= step <= 3993 and sum(r[0] == b"read" for r in rows) == 2, "Wrong read count")
    lookups = [r for line in keep.splitlines() if
               (r := line.split(b"\t"))[2:4] == [b"load", b"0"]]
    by_name = {name: a for a, _, name in files}
    with log.open(encoding="ascii") as stream:
        intervals = list(commands(stream, files, fields[5]))
    expanded, homes, durations = {}, {}, {}
    for arm, update, group, home, cap, slot, count in arms:
        pos, ordinary = GROUPS[group]
        require(table[pos] == (group, ordinary) and update == step and 0 <= slot < 4,
                "Wrong program")
        record, = [r for r in lookups if int(r[1]) == step and int(r[4]) == group]
        require((int(record[0]), int(record[5]), int(record[6])) == (arm, home, cap),
                "Different slot lookup")
        package = payload(ovl, romd, group, plan[group])
        (field, n, g, addr, length), = [tuple(map(int, r[1:])) for r in rows
                                        if r[0] == b"read" and int(r[3]) == group]
        require(length == len(package) == count*SECTOR <= cap and n == step and addr == home
                and fields[step-1] <= arm <= field < fields[step+7], "Bad expanded slot read")
        (start, end), = [(a, b) for a, b, label, extent in intervals if
                         not label.startswith("cut") and extent == (by_name["OVL.BIN"]+pos, count)
                         and arm <= a <= b <= field]
        durations[g] = end-start
        expanded[field, g] = count, digest(package)
        homes[g] = field, home, cap
    events = match_transfers(keep, programs(loader, table, expanded))
    groups = [e.group for e in events if e.step == step]
    require(any(groups[i:i+3] == [207, 14, 209] for i in range(len(groups)-2)), "Wrong trigger")
    copies = []
    marks = [r for r in rows if r[0] in (b"begin", b"end")]
    require(marks and len(marks)%2 == 0, "Incomplete copies")
    for begin, end in zip(marks[::2], marks[1::2]):
        require(begin[0] == b"begin" and end[0] == b"end" and begin[2:] == end[2:],
                "Unpaired copy")
        first, update, g, block, offset = map(int, begin[1:])
        last = int(end[1])
        field, home, cap = homes[g]
        require(step <= update < step+8 and field <= first <= last < fields[step+7]
                and block in plan[g] and offset == GROUPS[g][1]*SECTOR+plan[g].index(block)*8192,
                "Wrong source block")
        for r in lookups:
            if field <= int(r[0]) <= last:
                dest, size = map(int, r[5:7])
                require(dest+size <= home or dest >= home+cap, "Slot overwritten")
        require(not any(first <= a <= last and addr == by_name["ROMD.BIN"]+block
                        for a, _, _, (addr, _) in intervals), "Unexpected disc read")
        copies.append((first, last, update, block))
    served = block_returns(read, copies, romd)
    return events, dict(step=step-1, sectors={g: GROUPS[g][1]+4*len(plan[g]) for g in plan},
                        command_fields=durations, served=served,
                        copy_fields=sum(b-a for a, b, _, _ in copies))
