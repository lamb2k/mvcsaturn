"""Compare recorded tile events and missing counters on matched preload runs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import GAME, require, step_records
from tile_index import BASE, CAPACITY, STRIDE, events


def records(data):
    raw = data.replace(b"\r\n", b"\n")
    require(raw and raw.replace(b"\n", b"\r\n") == data and len(raw) % 128 == 0,
            "Invalid field stream")
    rows = [None] + list(struct.iter_unpack("<32I", raw))
    require(all(row[0] == i for i, row in enumerate(rows[1:], 1)), "Missing field")
    return rows


def tiles(read, start, opening, stop, *, miss_fields=None):
    """Measure [start, stop) by fetch field. A put can arrive in a later field."""
    scope, pictures = (records(read(f)) for f in ("scope.bin", "picture.bin"))
    require(1 <= start < opening < stop < len(scope) == len(pictures), "Invalid interval")
    prefix = []
    missed, uploaded = Counter(), Counter()
    after_opening = 0
    fetches, writes = Counter(), Counter()
    pending = lookup = None
    for f, op, key, arg in events(read("slots.bin")):
        if start <= f < opening:
            prefix.append((f, op, key, arg))
        if op in ("look", "inline", "init", "end"):
            if pending is not None and start <= pending < stop:
                missed[lookup] += 1
                after_opening += pending >= opening
                if miss_fields is not None:
                    miss_fields.append((pending, lookup))
            pending = None
            lookup = key if op == "look" else None
        elif op == "fetch":
            require(lookup == key and pending is None, "Unmatched tile fetch")
            pending = f
            fetches[f] += 1
        elif op == "put":
            slot, remainder = divmod(key - BASE, STRIDE)
            require(pending is not None and not remainder and 0 <= slot < CAPACITY,
                    "Invalid tile write")
            if start <= pending < stop:
                uploaded[lookup] += 1
            pending = lookup = None
            writes[f] += 1
    require(f == len(scope) and all(row[27] == writes[i] and row[28] == fetches[i]
            for i, row in enumerate(scope[1:], 1)), "Tile event counts disagree")
    require(prefix and all(pictures[i][5] <= pictures[i+1][5] for i in range(start, stop)),
            "Missing opening events or counter reset")
    summary = dict(fetches_without_upload=sum(missed.values()), uploads=sum(uploaded.values()),
                   misses_after_opening=after_opening,
                   missing_delta=pictures[stop][5] - pictures[start][5])
    return summary, prefix, missed, uploaded


def compare_tiles(before, after, last):
    a, left = step_records(before("step.tsv"), last)
    b, right = step_records(after("step.tsv"), last)
    require(last in (4000, 4100) and a[0] == b[0] and
            all(x[i] == y[i] for x, y in zip(left, right) for i in GAME),
            "Different fight")
    base, x, missed_a, good_a = tiles(before, a[5], a[160], a[4000])
    test, y, missed_b, good_b = tiles(after, b[5], b[160], b[4000])
    return dict(baseline=base, trial=test, same_event_prefix=x == y,
                same_step_fields_through_160=a[:161] == b[:161],
                same_missed_counts_by_key=missed_a == missed_b,
                extra_missed_fetches=sum((missed_b - missed_a).values()),
                fewer_missed_fetches=sum((missed_a - missed_b).values()),
                upload_keys_only_baseline=len(good_a.keys() - good_b.keys()),
                upload_keys_only_trial=len(good_b.keys() - good_a.keys()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    args = parser.parse_args()
    print(json.dumps(compare_tiles(lambda f: (args.baseline / f).read_bytes(),
                                   lambda f: (args.trial / f).read_bytes(), args.last), indent=2))
