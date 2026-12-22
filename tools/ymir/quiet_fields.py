"""Measure cadence away from sampled ROM activity in paired Classic logs.

Each interval requires two idle handshake samples and unchanged fill and
romwait counters. Trim two intervals from each edge of each such run by
default. Short unobserved reads and other work may still be present.
Rates sum elapsed PCM over selected intervals. Never join gaps across runs.
"""
import argparse
import csv
import json
from pathlib import Path

from field_gaps import active_rows


def select(rows, cadence, trim=2):
    if type(trim) is not int or trim < 0:
        raise ValueError("invalid trim")
    waits = []
    first = rows[0]["field"]
    for raw in csv.DictReader(cadence, delimiter="\t"):
        offset = int(raw["field"]) - first
        if not 0 <= offset < len(rows):
            continue
        if offset != len(waits):
            raise ValueError("missing or duplicate cadence field")
        row = rows[offset]
        if (int(raw["shown"]), int(raw["gtick"])) != (row["pic"], row["tick"]):
            raise ValueError("mismatched cadence counters")
        wait = int(raw["romwait"])
        if wait < 0 or (waits and waits[-1] > wait):
            raise ValueError("romwait reset")
        waits.append(wait)
    if len(waits) != len(rows) or "fills" not in rows[0]:
        raise ValueError("incomplete cadence or fill data")
    run = 0
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        if a["req"] == b["req"] == 0 and a["fills"] == b["fills"] and waits[i] == waits[i+1]:
            run += 1
            if run > 2 * trim:
                yield i - trim
        else:
            run = 0


def summarize(rows, indices):
    totals = {k: 0 for k in ("tick", "gf", "pic", "bank", "spriteHash", "playfield", "pixels")
              if k in rows[0]}
    previous, count, elapsed, longest, run = -2, 0, 0, 0, 0
    for i in indices:
        if not 0 <= i < len(rows)-1 or i <= previous:
            raise ValueError("invalid interval order")
        run = run + 1 if i == previous + 1 else 1
        longest = max(run, longest)
        previous = i
        count += 1
        a, b = rows[i:i+2]
        elapsed += b["pcm_frames"] - a["pcm_frames"]
        for k in totals:
            totals[k] += b[k]-a[k] if k in ("tick", "gf", "pic") else int(a[k] != b[k])
    if count and elapsed <= 0:
        raise ValueError("missing PCM time")
    return dict(intervals=count, longest_run=longest, pcm_frames=elapsed, totals=totals,
                per_pcm_second={k: round(v*44100/elapsed, 3) for k,v in totals.items()} if elapsed else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--fields", type=int, required=True)
    parser.add_argument("--trim", type=int, default=2)
    args = parser.parse_args()
    for path in args.paths:
        with (path/"timed.tsv").open() as f:
            rows = active_rows(f, args.fields)
        with (path/"cadence.tsv").open() as f:
            quiet = summarize(rows, select(rows, f, args.trim))
        print(json.dumps(dict(path=str(path), trim=args.trim, quiet=quiet,
                              full=summarize(rows, range(args.fields)))))
