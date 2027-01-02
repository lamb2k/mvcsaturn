"""Reconcile the mixed partition probe with completed sound file reads."""
import argparse
import json
from pathlib import Path

from compare import require, step_records
from park_check import music, report


def audit(events, completions, first, key, enabled):
    """Verify demand read dispatch, sector range and exactly one source per request."""
    disk = []
    for row in completions.splitlines():
        p = row.split()
        require(len(p) >= 8 and p[7] == b"same", "Unverified transfer")
        if p[3] == b"SND12.BIN" and int(p[0]) >= first:
            require(p[1:3] == [b"S", b"read"] and int(p[6]) == int(p[5]) * 2048,
                    "Unexpected effect completion")
            disk.append((int(p[0]), int(p[4]), int(p[5])))
    i = 0
    previous = first
    pending = None
    copies = []
    for row in events.splitlines():
        p = row.split()
        require(len(p) in (6, 9), "Malformed event")
        field, step = map(int, p[:2])
        pos, count, clip = map(int, p[3:6])
        require(field >= previous and step >= 1 and 0 <= pos < pos + count <= 53,
                "Invalid timestamp or file range")
        previous = field
        if p[2] == b"copy":
            require(len(p) == 6 and pending is not None and pending[1:] == (pos, count, clip),
                    "Unexpected partition copy")
            copies.append((clip, field - pending[0]))
            pending = None
            continue
        require(p[2] == b"read" and len(p) == 9 and pending is None, "Expected demand")
        done, total, used = map(int, p[6:])
        require(0 <= done <= total - count, "Invalid progress")
        eligible = enabled and field > key and pos <= 2 and done == 0 and total == count == 2
        require(used == int(eligible), "Wrong source")
        if used:
            pending = field, pos, count, clip
        else:
            require(i < len(disk) and disk[i][1:] == (pos, count) and disk[i][0] >= field,
                    "Missing or mismatched disc read")
            previous = disk[i][0]
            i += 1
    require(pending is None and i == len(disk) and bool(copies) == enabled,
            "Incomplete or duplicate transfers")
    return dict(disc=i, clip_and_duration=copies)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("sectors", help="Original 32 sectors in partition order")
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    parser.add_argument("--data-only", action="store_true")
    args = parser.parse_args()
    sectors = list(map(int, args.sectors.split(",")))
    require(len(sectors) == 32 and sectors[15] == 6116 and min(sectors) >= 3840,
            "Wrong partition layout")
    if not args.data_only:
        sectors[15] = -1

    def read(name):
        return (args.trial / name).read_bytes()

    result = report(lambda f: (args.baseline / f).read_bytes(), read, args.last, sectors)
    fields, _ = step_records(read("step.tsv"), args.last)
    result["effects"] = audit(read("effect63.tsv"), read("ldchk.tsv"), fields[0],
                              music(read, fields[0]), not args.data_only)
    print(json.dumps(result, indent=2))
