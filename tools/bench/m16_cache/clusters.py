"""Find packed cache misses in the same game update across M16 recordings."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import struct

from compare import LOAD, PUT, RECORD, requests, require, steps

PACKED_PUT = 0x02786394
RAW_PUT = 0x06010BDC


def recording(read, last=4000):
    fields, _ = steps(read("step.tsv"), last)
    start, stop = fields[5], fields[4000]
    raw = read("ranks.bin")
    requests(raw, start, stop)  # Check all call pairs, including the untimed tail.
    grouped = defaultdict(list)
    origins, supplied = {}, defaultdict(set)
    pending = None
    building = False
    for offset in range(0, len(raw), 2 * RECORD):
        left = struct.unpack_from(">10I", raw, offset)
        right = struct.unpack_from(">10I", raw, offset + RECORD)
        _, field, step, op, arg, x, size, _, _, caller = left
        if op == LOAD:
            require(0 <= arg < 3840 and x < 2048, "Invalid data address")
            require(not building, "Incomplete packed insertion")
            pending = None
            if right[8]:
                for key in range(arg, arg + 1 + (x + size - 1) // 2048):
                    source = origins.pop(key, None)
                    if source is not None and source != key and start <= field < stop:
                        supplied[source].add(key)
            else:
                pending = (arg, step - 1, start <= field < stop and x + size <= 2048)
            continue
        require(op == PUT and caller in (PACKED_PUT, RAW_PUT), "Unknown cache writer")
        key = (arg & 4095) - 1
        require(0 <= key < 3840, "Invalid inserted sector")
        if caller == PACKED_PUT:
            require(pending is not None, "Unpaired packed insertion")
            primary, update, eligible = pending
            if not building:
                if eligible:
                    grouped[update].append(primary)
            # Neighbours arrive first. The requested sector closes this block.
            building = key != primary
            if not building:
                pending = None
        else:
            require(not building, "Mixed packed and raw insertions")
            pending = None
        before = struct.unpack_from(">I", raw, offset + 1324)[0]
        after = struct.unpack_from(">I", raw, offset + RECORD + 1324)[0]
        delta = (after - before) & 0xFFFFFFFF
        require(delta in (0, 1), "Bad insertion counter")
        if delta:
            origins.pop(key, None)
            if caller == PACKED_PUT and start <= field < stop:
                origins[key] = primary

    require(not building, "Incomplete packed insertion")
    counts = Counter()
    for misses in grouped.values():
        # One vote per ordered pair per update, even if a key was requested twice.
        counts.update(set((a, b) for a, b in combinations(misses, 2) if a != b))
    return counts, supplied


def summarize(recordings, minimum):
    require(1 <= minimum <= len(recordings), "Invalid minimum recording count")
    votes, total = Counter(), Counter()
    supplied = defaultdict(set)
    for counts, used in recordings:
        votes.update(counts.keys())
        total.update(counts)
        for head, keys in used.items():
            supplied[head].update(keys)
    return [
        dict(first=a, later=b, recordings=votes[a, b], updates=total[a, b],
             first_neighbours_used=sorted(supplied[a]), later_neighbours_used=sorted(supplied[b]))
        for a, b in sorted(votes, key=lambda pair: (-votes[pair], -total[pair], pair))
        if votes[a, b] >= minimum
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--minimum", type=int, default=2)
    args = parser.parse_args()
    paths = [p.resolve() for p in args.directories]
    require(len(set(paths)) == len(paths), "Duplicate recording directory")
    runs = [recording(lambda name: (p / name).read_bytes(), args.last) for p in paths]
    print(json.dumps(summarize(runs, args.minimum), indent=2))
