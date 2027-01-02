"""Select and screen whole M16 ROMD blocks against retained recordings.

Supply the four distinct training inputs first. The remaining recordings are
only scored. The screen assumes the blocks are already present at update 0.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import struct

from compare import LOAD, RECORD, require, step_records
from evictions import entries
from holds import packed_reads
from preload_replay import history, POOL

FIRST = 820
LAST = 865


def plan(training):
    require(len(training) == 4, "Expected four distinct training inputs")
    first = defaultdict(list)
    location = {}
    for reads in training:
        seen = set()
        for call in reads:
            key = call["key"]
            require(location.setdefault(key, call["sector"]) == call["sector"], "Layout changed")
            if call["update"] < 1000 and key not in seen:
                seen.add(key)
                first[key].append(call["update"])
    chosen = [k for k, values in first.items() if len(values) >= 3]
    require(2 * len(chosen) <= LAST + 1 - FIRST, "Insufficient candidate pages")
    chosen.sort(key=lambda k: (-median(first[k]), k))
    return [(k, location[k], FIRST + 2 * i) for i, k in enumerate(chosen)]


def recording(read):
    step_data = read("step.tsv")
    last = len(step_data.splitlines()) - 2
    require(last in (4000, 4100), "Expected complete stage 3 recording")
    fields, steps = step_records(step_data, last)
    start, begin, end = fields[0], fields[5], fields[4000]
    raw = read("ranks.bin")
    calls = packed_reads(raw, read("ldchk.tsv"), start, end)
    timed = [c for c in calls if begin <= c["lookup"] < end]
    expiry = {page: end for page in range(FIRST, LAST + 1)}
    for at, _ in entries(raw, 0).values():
        if at < 0x3000 and POOL[at >> 4] in expiry:
            expiry[POOL[at >> 4]] = start
    for field, space in history(read, start, end):
        for page in expiry:
            if page not in space:
                expiry[page] = min(expiry[page], field)
    for pos in range(0, len(raw), 2 * RECORD):
        _, field, _, op, key = struct.unpack_from(">5I", raw, pos)
        if op == LOAD or field >= end:
            continue
        before = struct.unpack_from(">I", raw, pos + 1324)[0]
        after = struct.unpack_from(">I", raw, pos + RECORD + 1324)[0]
        if before == after:
            continue
        tag, at = struct.unpack_from(">HH", raw, pos + RECORD + 40)
        require(tag == key and (after - before) & 0xffffffff == 1, "Bad data write")
        if at < 0x3000 and POOL[at >> 4] in expiry:
            page = POOL[at >> 4]
            expiry[page] = min(expiry[page], field)
    return timed, expiry, tuple(row[9] for row in steps[:4001])


def screen(schedule, calls, expiry):
    slots = {key: (sector, min(expiry[page], expiry[page+1]))
             for key, sector, page in schedule}
    eligible = []
    for call in calls:
        if call["key"] in slots:
            sector, limit = slots[call["key"]]
            require(call["sector"] == sector, "Mismatched recording")
            if call["lookup"] < limit:
                eligible.append((call["update"], sector))
    return dict(packed_reads=len(calls), eligible=eligible, count=len(eligible))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    args = parser.parse_args()
    records = [recording(lambda f: (folder / f).read_bytes()) for folder in args.directories]
    require(len({r[2] for r in records[:4]}) == 4, "Duplicate training input")
    choice = plan([r[0] for r in records[:4]])
    scores = [screen(choice, reads, expiry) for reads, expiry, _ in records]
    print(json.dumps(dict(schedule=choice, training=scores[:4], evaluation=scores[4:]), indent=2))
