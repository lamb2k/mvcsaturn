"""Identify packed reads completing during each closed gap between presentations."""
import argparse
from bisect import bisect_right
from collections import Counter, deque
import json
from pathlib import Path
import struct

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, RECORD, picture_changes, requests, require, step_records
from evictions import entries


def packed_reads(raw, loader, start, end):
    """Pair completed packed reads with the misses and inserts that surround them."""
    requests(raw, start, end)
    transfers = deque()
    for line in loader.splitlines():
        parts = line.split()
        require(len(parts) >= 8 and parts[7] == b"same", "Unverified loader row")
        field, sector = int(parts[0]), int(parts[4])
        if field >= start and parts[3] == b"ROMD.BIN" and sector >= 3840:
            require((sector - 3840) % 4 == 0 and parts[5:7] == [b"4", b"8192"],
                    "Unexpected packed read")
            transfers.append((field, sector))
    previous = pending = active = None
    seen, demanded, completed = set(), set(), []
    for off in range(0, len(raw), 2 * RECORD):
        _, field, step, op, arg, x, size, _, _, caller = struct.unpack_from(">10I", raw, off)
        before = entries(raw, off)
        after = entries(raw, off + RECORD)
        require(previous is None or previous == before, "Broken cache history")
        previous = after
        seen.update(before)
        if op == LOAD:
            require(active is None, "Missing primary insertion")
            require(arg < 3840 and x < 2048 and arg * 2048 + x + size <= 3840 * 2048,
                    "Invalid load range")
            hit = struct.unpack_from(">I", raw, off + RECORD + 32)[0]
            pending = None
            keys = range(arg, arg + 1 + (x + size - 1) // 2048)
            if hit:
                require(all(k in before for k in keys), "Hit with missing tag")
            else:
                state = "present" if arg in before else "removed" if arg in seen else "unseen"
                pending = dict(key=arg, update=step - 1, lookup=field, state=state,
                               repeat=arg in demanded, single=len(keys) == 1)
            demanded.update(keys)
        elif caller == PACKED_PUT:
            key = (arg & 4095) - 1
            require(pending is not None and 0 <= key < 3840, "Orphan packed insertion")
            if active is None:
                require(transfers and pending["single"], "Unpaired packed read")
                done, sector = transfers.popleft()
                require(pending["lookup"] <= done <= field, "Read outside miss window")
                active = dict(**pending, done=done, sector=sector)
            if key == pending["key"]:
                completed.append(active)
                active = pending = None
        else:
            require(caller == RAW_PUT and active is None, "Unexpected writer")
            pending = None
        seen.update(after)
    require(not transfers and active is None, "Incomplete packed read history")
    return completed


def report(read, last=4000, limit=10):
    require(last in (3600, 4000, 4100) and limit > 0, "Invalid window")
    fields, _ = step_records(read("step.tsv"), last)
    start, end = fields[5], fields[min(last, 4000)]
    changes = picture_changes(read("visible.bin"), start, end)
    calls = packed_reads(read("ranks.bin"), read("ldchk.tsv"), fields[0], end)
    gaps = []
    for left, right in sorted(zip(changes, changes[1:]), key=lambda p: p[0] - p[1])[:limit]:
        rows = [r for r in calls if left < r["done"] <= right]
        gaps.append(dict(fields=right - left, start=left, end=right,
                         update=bisect_right(fields, left) - 1,
                         tags=Counter(r["state"] for r in rows), reads=rows))
    return gaps


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    print(json.dumps(report(lambda name: (args.directory / name).read_bytes(),
                            args.last, args.limit), indent=2))
