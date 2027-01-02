"""Check whether a failed data checksum followed an overlapping program save."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct

from compare import LOAD, PUT, RECORD, require, step_records

SAVE = 2676
SUM_PC = 0x06010CB8


def intervals(size, runs, pages):
    """Lengths are in 4 KiB pool pages. Exclude the unwritten final tail."""
    require(0 < size <= 53248 and size % 4 == 0, "Bad program size")
    seen = set()
    for run in runs:
        if not run:
            continue
        at, count = divmod(run, 16)
        region = range(at, at+count)
        require(size and count and at+count <= pages and seen.isdisjoint(region),
                "Invalid program run")
        seen.update(region)
        length = min(size, count * 4096)
        yield at * 4096, at * 4096 + length
        size -= length
    require(size == 0, "Short program save")


def saves(raw, pages):
    require(raw and len(raw) % (2 * SAVE) == 0, "Incomplete program cache trace")
    for i in range(0, len(raw), 2 * SAVE):
        first, op, group, _ = struct.unpack_from(">4I", raw, i)
        last, result, key, _ = struct.unpack_from(">4I", raw, i+SAVE)
        require(op in (1, 3) and result == op+1 and key == group and first <= last,
                "Unpaired program call")
        if op != 3:
            continue
        # M16 keep_store moves a successful save to the front.
        tag, size, *runs = struct.unpack_from(">HH8x3H", raw, i+SAVE+1328)
        if tag == group+1:
            yield first, last, group, list(intervals(size, runs, pages))


def overlaps(spans, born, failed, start, end):
    """Discard same-field boundaries because the relative order is unknown."""
    return [g for a, b, g, runs in spans if born < a and b < failed
            and any(lo < end and hi > start for lo, hi in runs)]


def failures(raw, branches, spans, begin, end):
    sums = defaultdict(list)
    for line in branches.splitlines():
        index, pc, value = map(int, line.split())
        if pc == SUM_PC:
            sums[index].append(value)
    require(raw and len(raw) % (2 * RECORD) == 0, "Incomplete rank trace")
    last_write = {}
    for i in range(0, len(raw), 2 * RECORD):
        serial, field, step, op, arg, offset, size = struct.unpack_from(">7I", raw, i)
        done, stop, _, status, key = struct.unpack_from(">5I", raw, i+RECORD)
        require(serial == done == 1+i//(2*RECORD) and not status and op in (LOAD, PUT)
                and key == arg and field <= stop, "Unpaired rank trace")
        counter = i+1320+(4 if op == PUT else 12)
        old, = struct.unpack_from(">I", raw, counter)
        new, = struct.unpack_from(">I", raw, counter+RECORD)
        delta = (new-old) & 0xffffffff
        require(delta <= 1, "Invalid cache counters")
        if op == PUT and delta:
            k = (arg & 4095)-1
            tag, at, check = struct.unpack_from(">HHI", raw, i+RECORD+40)
            require((tag & 4095) == k+1, "Write did not reach front")
            last_write[k] = stop, tag, at, check
        if op != LOAD or not delta or not begin <= field < end:
            continue
        actual = sums[serial]
        require(size and 1 <= len(actual) <= 1+(offset+size-1)//2048, "Missing checksum")
        tags = {}
        for j in range(160):
            tag, at, check = struct.unpack_from(">HHI", raw, i+40+j*8)
            if tag:
                k = (tag & 4095)-1
                require(k not in tags, "Duplicate cache entry")
                tags[k] = tag, at, check
        for j, value in enumerate(actual):
            k = arg+j
            require(k in tags and (value != tags[k][2]) == (j == len(actual)-1),
                    "Mismatched checksum path")
        tag, at, check = tags[k]
        born = None
        groups = []
        if k in last_write:
            born, *saved = last_write[k]
            require(tuple(saved) == (tag, at, check), "Different cache write")
            lo = at * 256
            hi = lo + 256 * (1+((tag >> 12) & 7))
            groups = overlaps(spans, born, field, lo, hi)
        yield dict(update=step-1, sector=k, stored=born, failed=field, groups=groups)


def report(read):
    data = read("step.tsv")
    fields, _ = step_records(data, len(data.splitlines())-2)
    mapping = read("rkpg.bin")
    pages, = struct.unpack_from(">I", mapping)
    require(0 < pages <= 704 and len(mapping) >= 4+pages*2, "Bad page count")
    require(len(set(struct.unpack_from(f">{pages}H", mapping, 4))) == pages,
            "Aliased pool pages")
    spans = list(saves(read("rk.bin"), pages))
    rows = list(failures(read("ranks.bin"), read("branches.tsv"), spans,
                         fields[5], fields[min(len(fields)-1, 4000)]))
    return dict(saves=len(spans), failures=len(rows), matched=sum(bool(r["groups"]) for r in rows),
                by_group=Counter(g for r in rows for g in set(r["groups"])), events=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.recording / f).read_bytes()), indent=2))
