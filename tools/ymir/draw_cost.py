"""Summarize private cost269 scanline samples from a single fight.

Observe elapsed slave FRT ticks at sequence changes, including waits.
A sampled PC is evidence of location only. The abandonment counter is
independent of texture misses and dropped sound requests.
"""
import argparse
import json
from math import ceil
from pathlib import Path


def report(lines, fields):
    previous = None
    times = []
    events = []
    first = None
    pending_from = None
    longest = None
    for line in lines:
        row = tuple(map(int, line.split()))
        if len(row) != 12:
            raise ValueError("expected twelve cost269 columns")
        field, scan, pc, pr, hand, done, started, shown, seq, ticks, abandoned, edsr = row
        if not 0 <= ticks <= 65535 or abandoned < 0:
            raise ValueError("invalid draw counters")
        # Count observed lines only. Do not interpolate over unsampled lines.
        if started != shown and edsr & 2:
            if pending_from is None or started != previous[6]:
                pending_from = (field, scan)
                count = 0
            count += 1
            if longest is None or count > longest["samples"]:
                longest = dict(samples=count, first=pending_from, last=(field, scan))
        else:
            pending_from = None
        if previous is None:
            first = field
        else:
            if field-previous[0] not in (0, 1) or row[:2] == previous[:2]:
                raise ValueError("missing field or duplicate scan sample")
            if seq-previous[8] not in (0, 1) or abandoned-previous[10] not in (0, 1):
                raise ValueError("counter reset or skipped event")
            if seq != previous[8]:
                times.append(ticks)
            if abandoned != previous[10]:
                events.append(dict(field=field, scan=scan, previous_pc=hex(previous[2]),
                                   previous_pr=hex(previous[3]), pending_swap=started != shown,
                                   cef=bool(edsr & 2), hand=hand, done=done, pending_from=pending_from))
        previous = row
    if not times or fields < 1 or previous[0]-first+1 != fields:
        raise ValueError("incomplete window or no published draws")
    times.sort()
    return dict(first=first, fields=fields, sequences=len(times), p50=times[ceil(len(times)/2)-1],
                p95=times[ceil(len(times)*.95)-1], maximum=times[-1],
                longest_finished_pending=longest, abandonments=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--fields", type=int, default=900)
    args = parser.parse_args()
    for path in args.paths:
        with path.open() as stream:
            print(json.dumps(dict(path=str(path), **report(stream, args.fields))))
