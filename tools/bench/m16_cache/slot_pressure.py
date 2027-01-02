"""Trace low RAM slot changes in a closed interval of an M16 fight."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require, step_records

BASES = (0x22C1E0, 0x2391E0, 0x243CF0, 0x24E8E0)
EMPTY = 65535


def directory(data):
    require(data[:8] == b"OVLE\0\0\0\xf0", "Unexpected M16 overlay directory")
    result = {}
    for group in range(240):
        _, sector, _, size = struct.unpack_from(">4H", data, 8 + 8 * group)
        n = (size + 2047) // 2048
        require(sector >= 2 and sector not in result and size >= 16 and size % 4 == 0
                and (sector + n) * 2048 <= len(data), "Invalid overlay range")
        result[sector] = group, n
    return result


def rows(raw, begin, end):
    for line in raw.splitlines():
        parts = line.split()
        if begin <= int(parts[0]) < end:
            yield parts


def selections(raw, begin, end):
    pending = None
    for row in rows(raw, begin, end):
        require(row[2] == b"pick" and len(row) >= 28, "Expected picker log")
        if row[3] == b"0":
            require(pending is None, "Nested picker call")
            pending = row
            continue
        require(row[3] == b"1" and pending and pending[4] == row[4]
                and pending[16:20] == row[16:20], "Incomplete or changing picker call")
        pending = None
        slot = int(row[7])
        require(0 <= slot < 12 or slot == 255, "Invalid selection")
        if slot >= 4:
            continue
        slots = [tuple(map(int, v.split(b":"))) for v in row[16:20]]
        require(all(len(x) == 4 for x in slots) and tuple(x[1] for x in slots) == BASES,
                "Low RAM slots moved")
        require(not slots[slot][3], "Active victim")
        yield int(row[0]), int(row[4]), slot, tuple(x[0] for x in slots)
    require(pending is None, "Picker call crossed boundary")


def loads(raw, begin, end):
    pending = None
    for row in rows(raw, begin, end):
        if row[2] != b"load" or int(row[5]) not in BASES:
            continue
        if row[3] == b"0":
            require(pending is None, "Nested program lookup")
            pending = row
            continue
        require(row[3] == b"1" and pending and pending[4:7] == row[4:7]
                and row[7] in (b"0", b"1"), "Incomplete program lookup")
        yield int(pending[0]), int(row[4]), BASES.index(int(row[5])), int(row[7])
        pending = None
    require(pending is None, "Program lookup crossed boundary")


def pressure(picks, lookups, transfers):
    """Use intervals free of speculative selections and unfinished reads."""
    require(len(picks) == len(lookups), "Unmatched picks or lookups")
    events = []
    reads = []
    expected = None
    for (start, wanted, pos, before), (field, group, slot, hit) in zip(picks, lookups):
        require(start <= field and (wanted, pos) == (group, slot), "Wrong selection")
        require(group not in before and (expected is None or expected == before),
                "Broken slot history")
        expected = before[:slot] + (group,) + before[slot+1:]
        if events:
            require(start >= events[-1]["field"], "Overlapping requests")
        if not hit:
            reads.append((field, group, len(events)))
        events.append(dict(field=field, group=group, slot=slot, victim=before[slot],
                           residents=before, saved_hit=bool(hit)))
    require(len(reads) == len(transfers), "Program misses and disc completions differ")
    for (field, group, i), (done, loaded) in zip(reads, transfers):
        require(field <= done and group == loaded, "Wrong disc completion")
        require(i+1 == len(picks) or done <= picks[i+1][0], "Unfinished transfer")
    return events


def report(read, table, lo, hi):
    data = read("step.tsv")
    fields, _ = step_records(data, len(data.splitlines()) - 2)
    require(0 <= lo < hi < len(fields), "Bad update range")
    begin, end = fields[lo], fields[hi]
    picks = list(selections(read("pick.tsv"), begin, end))
    lookups = list(loads(read("keep.tsv"), begin, end))
    targets = {group for _, group, _, _ in lookups}
    transfers = []
    for row in rows(read("ldchk.tsv"), begin, end):
        if row[3] != b"OVL.BIN" or row[4] == b"0":
            continue
        group, count = table[int(row[4])]
        require(int(row[5]) == count and row[7] == b"same", "Invalid program read")
        if group in targets:
            transfers.append((int(row[0]), group))
    events = pressure(picks, lookups, transfers)
    return dict(refreshes=end-begin, reads=Counter(g for _, g in transfers),
                used_slots=sorted({e["slot"] for e in events}),
                replacements=Counter(e["victim"] for e in events if e["victim"] != EMPTY),
                events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("ovl", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.recording / f).read_bytes(),
                            directory(args.ovl.read_bytes()), args.start, args.end), indent=2))
