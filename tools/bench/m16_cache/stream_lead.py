"""Audit the first fight stream fill and compare complete Trial 4 replays."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path

from action_trial import digest
from burst_retention import compare
from compare import require, step_records
from drive_overlap import commands, directory
from opening_programs import requests
from park_check import music
from slot_pressure import directory as programs

TRACK = "MUS2D.BIN"
SECTOR = 2048
STOCK = ((0, 1), (1, 10), (11, 2))
COMBINED = ((0, 3), (3, 10))


def deliveries(loader, intervals, base, prefix, first, key, plan):
    """Check all completed reads up to key-on and charge cuts separately."""
    rows = [x for line in loader.splitlines()
            if first <= int((x := line.split())[0]) <= key and x[3].startswith(b"MUS")]
    require(len(prefix) == 13*SECTOR and len(rows) == len(plan), "Wrong startup length")
    assigned = []
    end = 0
    for row, (offset, count) in zip(rows, plan):
        field = int(row[0])
        require(len(row) == 9 and row[1] == b"S" and row[3] == TRACK.encode()
                and row[2] == (b"nwread" if offset else b"read") and row[7] == b"same"
                and list(map(int, row[4:7])) == [offset, count, count*SECTOR],
                "Wrong startup transfer")
        require(offset == end, "Discontinuous music")
        end += count
        require(int(row[8], 16) == digest(prefix[offset*SECTOR:end*SECTOR]),
                "Wrong startup bytes")
        matches = [(a, b) for a, b, label, extent in intervals
                   if (assigned[-1][2] if assigned else first) <= a <= b <= field
                   and label in ("first_music", "repeat_music") and extent == (base+offset, count)]
        require(len(matches) == 1, "Missing or ambiguous drive command")
        assigned.append((*matches[0], field))
    active = [label for a, _, label, _ in intervals
              if assigned[0][0] <= a < assigned[-1][1] and label.endswith("_music")]
    require(end == 13 and len([s for s in active if not s.startswith("cut")]) == len(assigned),
            "Extra startup command")
    return assigned, active.count("cut_music")


def commits(raw, fields, transfers, key):
    """The emulator checks the ring against the image at both returns."""
    rows = [x.split() for x in raw.splitlines()]
    expected = [(b"read", 3), (b"header", 3), (b"commit", 4096), (b"copy", 4096),
                (b"lead", 4096), (b"commit", 20480), (b"copy", 20480), (b"key", 24576)]
    require(len(rows) == len(expected), "Incomplete ring log")
    times = []
    for row, (event, n) in zip(rows, expected):
        require(len(row) == 4 and row[0] == event and int(row[3]) == n, "Wrong ring operation")
        field, step = map(int, row[1:3])
        require(1 <= step <= 4000 and fields[step-1] <= field <= fields[step],
                "Unexpected update")
        times.append(field)
    require(times == sorted(times) and times[0] <= transfers[0][0]
            and transfers[0][2] <= times[1] and times[4] <= transfers[1][0]
            and transfers[1][2] <= times[5] and abs(times[-1]-key) <= 1,
            "Ring and drive disagree")
    return times[4]-times[1], times[-1]-times[5]


def startup(read, log, files, prefix, last, combined=False):
    f, _ = step_records(read("step.tsv"), last)
    key = music(read, f[0])
    base, = [a for a, _, name in files if name == TRACK]
    with log.open(encoding="ascii") as source:
        intervals = list(commands(source, files, f[0]))
    transfers, cuts = deliveries(read("ldchk.tsv"), intervals, base, prefix, f[0], key,
                                 COMBINED if combined else STOCK)
    start = transfers[0][0]
    waiting = [label for a, _, label, _ in intervals
               if transfers[0][1] <= a < transfers[-1][0] and not label.endswith("_music")]
    summary = dict(step=bisect_right(f, start)-1, start=start-f[0],
                   deliveries=[t-f[0] for _, _, t in transfers], cuts=cuts,
                   drive_fields=sum(b-a for a, b, _ in transfers), key=key-f[0],
                   elapsed=key-start, other_commands=waiting)
    if combined:
        summary["commit_fields"] = commits(read("lead189.tsv"), f, transfers, key)
    return summary


def compare_lead(control, trial, logs, files, table, prefix, origin):
    last = 4100 if origin == 39600 else 4000
    stock = startup(control, logs[0], files, prefix, last)
    test = startup(trial, logs[1], files, prefix, last, True)
    require((stock["step"], stock["start"]) == (test["step"], test["start"]),
            "Header moved before intervention")
    def audit(read, keep, loader, table, fields, log):
        return requests(keep, loader, table), test
    result = compare(control, trial, logs, files, table, None, origin, stock["step"],
                     package_audit=audit)
    result["stock"] = stock
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--logs", nargs=2, type=Path, required=True)
    parser.add_argument("--origin", type=int, required=True, choices=(3948, 39600, 35000, 8240))
    args = parser.parse_args()
    with args.image.open("rb") as stream:
        files = directory(stream)
        def get(name, limit):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            stream.seek((a-150)*SECTOR)
            return stream.read(min(b-a, limit)*SECTOR)
        table = programs(get("OVL.BIN", 65536))
        prefix = get(TRACK, 13)
    result = compare_lead(lambda n: (args.control/n).read_bytes(),
                          lambda n: (args.trial/n).read_bytes(),
                          args.logs, files, table, prefix, args.origin)
    print(json.dumps(result, indent=2))
