"""Compare flip266 source lists with sampled SNAP_GF and draw GF.

Use a contiguous, non-wrapping game counter range within one active fight.
A list hash includes offscreen objects. Sampling can miss short-lived states.
The result cannot prove pixel equivalence, button consumption or scanout.
"""
import argparse
import csv
import json
from pathlib import Path


def source(lines):
    flips, pads = {}, {}
    for line in lines:
        tag, *values = line.split()
        row = list(map(int, values))
        if tag not in ("P", "F") or len(row) != (3 if tag == "P" else 12):
            raise ValueError("invalid flip266 row")
        field, gf = row[:2]
        table = pads if tag == "P" else flips
        if gf in table or (table and gf != next(reversed(table)) + 1):
            raise ValueError("duplicate or missing game counter")
        if tag == "F" and not (0 <= row[3] < 1024):
            raise ValueError("object list outside bounded scan")
        table[gf] = row
    if not flips or flips.keys() != pads.keys():
        raise ValueError("unpaired flip and pad counters")
    return {gf: (row[3:5], row[5:8], row[8:], pads[gf][2]) for gf, row in flips.items()}


def coverage(states, samples, start, end):
    span = range(start, end+1)
    if start >= end or any(g not in states for g in span):
        raise ValueError("incomplete game window")
    def hashes(keys):
        return {states[g][0][1] for g in keys if g in states}
    unique = hashes(span)
    result = dict(states=len(span), unique=len(unique))
    for key in ("snap", "plotGF"):
        ids = {int(row[key]) for row in samples}
        inside = ids.intersection(span)
        result[key] = dict(sampled_ids=len(inside), absent_inside=len(unique-hashes(inside)),
                           absent_across_trace=len(unique-hashes(ids)))
    return result


def compare(a, b, start, end):
    result = {}
    for i, label in enumerate(("objects", "io", "actors", "pad")):
        diffs = [g for g in range(start, end+1) if a[g][i] != b[g][i]]
        result[label] = dict(count=len(diffs), first=diffs[0] if diffs else None)
    return result


def load(path, start, end):
    with (path / "flip266.tsv").open() as stream:
        states = source(stream)
    with (path / "timed.tsv").open() as stream:
        rows = [r for r in csv.DictReader(stream, delimiter=" ") if int(r["active"])]
    if not rows or any(int(r["field"]) != int(rows[0]["active"])+i for i, r in enumerate(rows)):
        raise ValueError("missing active field")
    return states, coverage(states, rows, start, end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    a, x = load(args.control, args.start, args.end)
    b, y = load(args.trial, args.start, args.end)
    print(json.dumps(dict(control=x, trial=y, differences=compare(a, b, args.start, args.end))))
