"""Audit diagnostic game-counter pad replay, without changing emulator state.

The reference and candidate use flip266.tsv. The observer records every
replacement in skew268.txt as field, game counter, original and applied word.
Only the common prefix has reference input. Equality at map_pad cannot prove
which values gameplay code consumed.
"""
import argparse
import json
from pathlib import Path
from object_coverage import source, compare


def capture(lines):
    rows = list(lines)
    states = source(rows)
    fields = {}
    for line in rows:
        tag, frame, gf, *rest = line.split()
        if tag == "P":
            if not 0 <= int(rest[0]) < 2**32:
                raise ValueError("invalid pad word")
            fields[int(gf)] = int(frame)
    return states, fields


def audit(reference, replay, replacements):
    original, _ = capture(reference)
    candidate, fields = capture(replay)
    start = min(original)
    end = min(max(original), max(candidate))
    if start != min(candidate) or start >= end:
        raise ValueError("no shared opening")
    changes = []
    for line in replacements:
        field, gf, before, after = map(int, line.split())
        if not start <= gf <= end or field != fields[gf] or (changes and gf <= changes[-1]):
            raise ValueError("invalid correction location")
        if not 0 <= before < 2**32 or before == after or after != original[gf][3] or after != candidate[gf][3]:
            raise ValueError("invalid correction value")
        changes.append(gf)
    differences = compare(original, candidate, start, end)
    if differences["pad"]["count"]:
        raise ValueError("replayed pad differs from reference")
    return dict(start=start, end=end, corrected=changes, differences=differences,
                reference_tail=max(original)-end, live_tail=max(candidate)-end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    with (args.reference / "flip266.tsv").open() as ref, (args.trial / "flip266.tsv").open() as trial, \
            (args.trial / "skew268.txt").open() as log:
        print(json.dumps(audit(ref, trial, log)))
