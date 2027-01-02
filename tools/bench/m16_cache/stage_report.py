"""Account for loading, the first music start and guest CD partition reads."""
import argparse
import json
from pathlib import Path

from compare import compare, require, step_records
from park_check import audit, music

SECTORS = (
    3916, 4316, 4328, 4356, 4368, 4484, 4488, 4528,
    4900, 5416, 5420, 5424, 5552, 5604, 6068, 6116,
    6836, 6880, 6884, 6896, 7048, 7056, 7064, 8096,
    8220, 8236, 8240, 8244, 8248, 8524, 8868, 8900,
)


def check_stage(trace, drive, first):
    rows = [row.split() for row in trace.splitlines()]
    require(len(rows) >= 4 and all(len(r) == 4 for r in rows[:2]), "Short staging log")
    start, end = rows[:2]
    require(start[1:3] == [b"0", b"begin"] and end[1:3] == [b"0", b"staged"]
            and start[3] == end[3], "Invalid staging calls")
    lo, hi = int(start[0]), int(end[0])
    require(0 < lo <= hi < first, "Staging crossed into the opening")
    prior = hi
    for r in rows[2:]:
        require(len(r) == 6 and r[2:4] == [b"held", b"128"] and int(r[0]) >= prior,
                "Missing partition or out-of-order inspection")
        used, reserved = map(int, r[4:])
        require(min(used, reserved) >= 0 and used + reserved <= 72, "Controller over capacity")
        prior = int(r[0])
    require(rows[2][1] == b"0" and int(rows[2][0]) == hi and rows[3][1] == b"1"
            and int(rows[3][0]) >= first, "Missing load or opening inspection")
    commands = [row.split() for row in drive.splitlines()]
    require(all(len(c) == 17 for c in commands), "Bad drive record")
    reads = [c for c in commands if int(c[5]) == 55542]
    require(len(reads) == 1, "Expected exactly one preload")
    read = reads[0]
    require(read[6] == b"128" and read[15] == b"done"
            and lo <= int(read[0]) <= int(read[14]) <= hi, "Invalid preload command")
    return hi - lo, [int(r[0]) for r in rows[4:]]


def report(before, after, drive, last, enabled):
    require(before("ram0.bin") == after("ram0.bin"), "Opening RAM changed")
    base, _ = step_records(before("step.tsv"), last)
    trial, _ = step_records(after("step.tsv"), last)
    duration, inspections = check_stage(after("stage65.tsv"), drive, trial[0])
    key_a, key_b = music(before, base[0]), music(after, trial[0])
    disk = []
    for line in after("ldchk.tsv").splitlines():
        row = line.split()
        require(len(row) >= 8 and row[7] == b"same", "Unverified disc transfer")
        if row[3] == b"ROMD.BIN" and int(row[0]) >= trial[0] and int(row[4]) >= 3840:
            require(row[5:7] == [b"4", b"8192"], "Invalid block size")
            disk.append((int(row[0]), int(row[4])))
    trace = after("park60.tsv")
    if enabled:
        copies = audit(trace, SECTORS, disk, key_b)
        require(copies[0][0] > key_b, "Transfer before music start")
    else:
        rows = [row.split() for row in trace.splitlines()]
        require(rows and rows[0][1:] == [b"1", b"init", b"0"], "Control expected")
        require(len(rows) == 1 + len(disk) and disk, "Missing ordinary requests")
        prior = int(rows[0][0])
        for row, (done, sector) in zip(rows[1:], disk):
            require(len(row) == 5 and row[2] == b"defer" and int(row[3]) == sector
                    and row[4] == b"-1" and prior <= int(row[0]) <= done, "Control mismatch")
            prior = done
        copies = []
    require(len(copies) == len(inspections) and
            all(start <= when <= end for (start, end, _), when in zip(copies, inspections)),
            "Missing inspection during retained read")
    shift = trial[0] - base[0]
    return dict(staging_fields=duration, step_zero_shift=shift,
                first_music_shift=key_b - key_a, music_shift_from_zero=key_b - key_a - shift,
                end_shift=trial[4000] - base[4000], copies=len(copies),
                comparison=compare(before, after, last))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("drive", type=Path)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    parser.add_argument("--load-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.baseline / f).read_bytes(),
                            lambda f: (args.trial / f).read_bytes(), args.drive.read_bytes(),
                            args.last, not args.load_only), indent=2))
