"""Audit program cache admissions against the actual slave lookups and transfers."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from compare import require
from match_stalls import scope
from slot_pressure import directory


def snapshot(row):
    """Subtract saved copies from pool pages without an owner at one store."""
    pool = list(map(int, row[17].split()))
    free = set(pool)
    require(len(pool) == len(free) and all(0 <= i < 704 for i in free), "Bad pool indices")
    copies = {}
    for record in row[18].split():
        group, size, age, a, b, c = map(int, record.split(b":"))
        pages = []
        for run in (a, b, c):
            start, count = divmod(run, 16)
            require(not run or count, "Empty saved extent")
            pages.extend(range(start, start+count))
        require(group not in copies and size > 0 and len(pages) == (size+4095)//4096
                and len(set(pages)) == len(pages) and free.issuperset(pages),
                "Invalid or overlapping program pages")
        free.difference_update(pages)
        copies[group] = (age, pages)
    return free, copies


def attempts(raw):
    """Measure room at entry and the actual cache result. Page counts alone cannot prove fit."""
    pending = None
    events = []
    for line in raw.splitlines():
        row = line.split(b"\t")
        if row[2] != b"store":
            continue
        require(len(row) == 20 and row[3] in (b"0", b"1"), "Bad save record")
        group, dst, size = map(int, row[4:7])
        if row[3] == b"0":
            require(pending is None and size > 0, "Nested or empty save")
            pending = row
            continue
        require(pending and pending[4:7] == row[4:7] and int(row[0]) >= int(pending[0]),
                "Mismatched save")
        free, before = snapshot(pending)
        _, after = snapshot(row)
        admitted = int(row[9])-int(pending[9])
        refused = int(row[12])-int(pending[12])
        require((admitted, refused) in ((1, 0), (0, 1)) and bool(admitted) == (group in after),
                "Unresolved save")
        events.append(dict(update=int(pending[1])-1, group=group, destination=dst,
                           need=(size+4095)//4096, free=len(free), saved=bool(admitted),
                           pages=after[group][1] if admitted else [],
                           oldest=max((age for age, _ in before.values()), default=None),
                           dropped=sorted(before.keys()-after.keys())))
        pending = None
    require(pending is None, "Missing save return")
    return events


def lookups(raw, loader, table):
    """Match each slave miss to its verified disc completion in order."""
    calls = []
    pending = None
    for line in raw.splitlines():
        row = line.split(b"\t")
        if row[2] != b"load":
            continue
        require(len(row) == 20 and row[3] in (b"0", b"1"), "Invalid lookup")
        if row[3] == b"0":
            require(pending is None, "Nested lookup")
            pending = row
            continue
        require(pending and pending[4:7] == row[4:7] and int(row[0]) >= int(pending[0])
                and row[7] in (b"0", b"1"), "Mismatched lookup")
        calls.append((int(pending[1])-1, int(row[4]), int(row[7]), int(row[0])))
        pending = None
    require(pending is None, "Unfinished lookup")
    transfers = []
    for line in loader.splitlines():
        row = line.split()
        if row[3] != b"OVL.BIN" or int(row[4]) == 0:
            continue
        group, sectors = table[int(row[4])]
        require(len(row) == 9 and row[1:3] == [b"S", b"read"] and row[7] == b"same"
                and int(row[5]) == sectors and int(row[6]) == sectors*2048, "Bad program transfer")
        transfers.append((group, int(row[0])))
    misses = [(group, field) for _, group, hit, field in calls if not hit]
    require(len(misses) == len(transfers) and all(
        g == actual and start <= end and (i+1 == len(misses) or end <= misses[i+1][1])
        for i, ((g, start), (actual, end)) in enumerate(zip(misses, transfers))
    ), "Unmatched program transfer")
    return calls


def candidates(histories):
    """Find a saved copy with no later lookup immediately before a reused program.

    Require two agreeing histories. A third use of the first program or a
    conflicting sequence in any other history disqualifies the pair.
    """
    support = defaultdict(list)
    veto = set()
    for index, calls in enumerate(histories):
        positions = defaultdict(list)
        for j, (_, group, _, _) in enumerate(calls):
            positions[group].append(j)
        for group, indices in positions.items():
            if len(indices) == 1:
                continue
            if len(indices) != 2 or indices[-1]+1 >= len(calls):
                veto.add(group)
                continue
            target = calls[indices[0]+1][1]
            if (positions[target][-1] <= indices[-1]+1 or any(
                    calls[j][2] or calls[j+1][:3] != (calls[j][0], target, 0) for j in indices)):
                veto.add(group)
                continue
            support[group].append((index, target, len(positions[target])))
    return [dict(skip=g, keep=rows[0][1], evidence=rows)
            for g, rows in sorted(support.items()) if g not in veto and len(rows) >= 2
            and len({target for _, target, _ in rows}) == 1]


def train(readers, table):
    from match_prediction import CONTROLS, run
    histories = []
    for read, expected in zip(readers, (*CONTROLS, (40, 3, 65000)), strict=True):
        run(read, *expected)
        histories.append(lookups(read("keep.tsv"), read("ldchk.tsv"), table))
    return candidates(histories)


def audit(before, after, table):
    """Check the single 152 admission override on the stage 3 partner 2 test."""
    profiles = []
    entries = []
    for read in (before, after):
        raw = read("keep.tsv")
        entries.append([(int(row[1]), int(row[4]))
                        for row in (line.split(b"\t") for line in raw.splitlines())
                        if row[2:4] == [b"group", b"0"]])
        profiles.append((lookups(raw, read("ldchk.tsv"), table), attempts(raw)))
    require(entries[0] and entries[0] == entries[1], "Changed outer program demand")
    (left, old), (right, new) = profiles
    require(len(left) == len(right) and all(a[:2] == b[:2] for a, b in zip(left, right)),
            "Program demand changed")
    calls = [(u, hit, field) for u, g, hit, field in right if g == 152]
    trace = [tuple(map(int, line.split())) for line in after("admit231.tsv").splitlines()]
    deliveries = [int(row[0]) for row in map(bytes.split, after("ldchk.tsv").splitlines())
                  if row[3] == b"OVL.BIN" and int(row[4]) and table[int(row[4])][0] == 152]
    require(len(trace) == len(calls) == len(deliveries) == 2 and all(
        not hit and len(row) == 5 and field <= end <= row[0] and row[1:] == (u+1, 152, 0x28e550, bit)
        for (u, hit, field), row, bit, end in zip(calls, trace, (0, 1 << 24), deliveries)
    ), "Unexpected admission override")
    saves = [e for e in old if e["group"] == 152]
    require(len(saves) == 1 and saves[0]["saved"] and saves[0]["update"] == calls[-1][0]
            and not any(e["group"] == 152 for e in new), "Unexpected saved copy")
    changes = [dict(update=a[0], group=a[1], hit=bool(b[2]))
               for a, b in zip(left, right) if a[2] != b[2]]
    return dict(outer_entries=len(entries[0]), lookups=len(left), changed=changes, control=old, trial=new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("ovl", type=Path)
    parser.add_argument("--histories", type=Path, nargs=4, help="four stage prediction inputs in order")
    args = parser.parse_args()

    def recording(path):
        return scope(lambda name: (path/name).read_bytes(), 39600)[0]

    table = directory(args.ovl.read_bytes())
    report = audit(recording(args.control), recording(args.trial), table)
    if args.histories:
        readers = [lambda name, root=root: (root/name).read_bytes() for root in args.histories]
        report["candidates"] = train(readers, table)
    print(json.dumps(report, indent=2))
