"""Find complete 16-byte lookup requirements for observed 1 KiB fill runs.

Existing key placement matters for spanning reads. Report every slow-path
read touching a target run, even if this overestimates the keys required.
"""
import struct
from collections import defaultdict
from fill_replay import replay


def demand(initial, events, start, end):
    if start >= end:
        raise ValueError("empty interval")
    _, fills = replay(initial, events)
    targets = {page*4+granule//16+i
               for field, _, page, granule, _, size in fills if start <= field < end
               for i in range(size//1024)}
    keys = struct.unpack_from("<28I", initial, 120)
    seen = set()
    needs = defaultdict(set)
    pairs = defaultdict(set)
    wide = set()
    first = {}
    for field, _, read, addr, size, _, _ in struct.iter_unpack("<7I", events):
        if not read:
            continue
        addr &= 0x3fffff
        last = addr+size-1
        span = range(addr//16, last//16+1)
        seen.update(span)
        for run in range(addr//1024, last//1024+1):
            if run not in targets:
                continue
            first.setdefault(run, field)
            needs[run].update(span)
            if size > 16:
                wide.add(run)
            elif len(span) == 2:
                pairs[run].add(span[0])
    runs = [dict(run=r, first=first.get(r), keys=sorted(needs[r]), adjacent=sorted(pairs[r]),
                 too_wide=r in wide) for r in sorted(targets)]
    return dict(runs=runs, unseen_slots=[i for i,k in enumerate(keys) if k not in seen])


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    print(json.dumps(demand((args.route/"initial278.bin").read_bytes(),
                            (args.route/"access278.bin").read_bytes(), args.start, args.end)))
