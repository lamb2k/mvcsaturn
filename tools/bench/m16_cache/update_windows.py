"""Follow the same update ranges across recordings, without pairing picture serials."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path

from compare import GAME, picture_changes, require, step_records
from drive_overlap import commands, directory


def overlap(cmd, left, right):
    return any(start < right and end > left for start, end, *_ in cmd)


def windows(fields, changes, cmd, start):
    """Anchor to non-overlapping update ranges on the reference reader."""
    result = []
    skipped = 0
    for left, right in zip(changes, changes[1:]):
        if left <= fields[start] or not 6 <= right-left <= 9 or overlap(cmd, left, right):
            continue
        lo = bisect_right(fields, left)-1
        hi = bisect_right(fields, right)-1
        if hi == lo:
            skipped += 1
            continue
        require(start <= lo < hi < len(fields) and (not result or result[-1][1] <= lo),
                "Overlapping or invalid update range")
        result.append((lo, hi))
    return result, skipped


def load(read, drive, files, last):
    require(last in (4000, 4100), "Unexpected recording length")
    fields, rows = step_records(read("step.tsv"), last)
    changes = picture_changes(read("visible.bin"), fields[5], fields[4000])
    warmup = fields[0]-60
    lines = list(drive)
    require(lines and int(lines[0].split()[0]) < warmup, "Missing drive history")
    cmd = list(commands(lines, files, warmup))
    require(cmd and any(start >= fields[1500] for start, *_ in cmd), "Missing later drive trace")
    return fields, rows, changes, cmd


def compare_windows(reference, comparison):
    a, rows, pic, command_a = reference
    b, other, _, command_b = comparison
    require(len(rows) == len(other) and a[0] == b[0] and
            all(x[i] == y[i] for x, y in zip(rows, other) for i in GAME),
            "Different gameplay")
    spans, skipped = windows(a, pic, command_a, 1500)
    totals = Counter()
    details = []
    for lo, hi in spans:
        before, after = a[hi]-a[lo], b[hi]-b[lo]
        busy = overlap(command_a, a[lo], a[hi]) or overlap(command_b, b[lo], b[hi])
        group = "drive" if busy else "clear"
        totals[group] += 1
        totals[group+"_reference_fields"] += before
        totals[group+"_comparison_fields"] += after
        totals[group+("_longer" if after > before else "_same" if after == before else "_shorter")] += 1
        details.append([lo, hi, before, after, group])
    return dict(nonempty=len(spans), no_updates=skipped, totals=dict(totals), ranges=details)


def detail(run, start, stop):
    """Keep absolute fields so the preceding and following pictures are identifiable."""
    fields, _, changes, cmd = run
    require(5 <= start < stop <= 4000, "Invalid update interval")
    left, right = fields[start], fields[stop]
    return dict(fields=[left, right], elapsed=right-left,
                changes=[t for t in changes if left <= t < right],
                commands=[(x, y, kind, key) for x, y, kind, key in cmd if x < right and y > left])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("comparison", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--detail", type=int, nargs=2, metavar=("START", "STOP"))
    args = parser.parse_args()
    with args.image.open("rb") as iso:
        files = directory(iso)
    def run(path):
        with path.with_suffix(".dsk").open() as drive:
            return load(lambda f: (path/f).read_bytes(), drive, files, args.last)
    reference, comparison = run(args.reference), run(args.comparison)
    result = compare_windows(reference, comparison)
    if args.detail:
        result["detail"] = [detail(item, *args.detail) for item in (reference, comparison)]
    print(json.dumps(result, indent=2))
