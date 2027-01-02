"""Find existing packed reads that precede bursts of first requests.

This screens recorded calls. An existing copy can still benefit from promotion.
Only a paired replay tests the cost of changing the order or content.
"""
import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import struct

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, RECORD, requests, require, step_records


@dataclass(frozen=True)
class Block:
    step: int
    key: int
    timed: bool
    first_request: bool
    neighbours: tuple
    refreshed: frozenset


def recording(read, last=None, *, events=None):
    data = read("step.tsv")
    if last is None:
        last = len(data.splitlines()) - 2
    require(last in (3600, 4000, 4100), "Unexpected recording length")
    fields, _ = step_records(data, last)
    start, stop = fields[5], fields[min(4000, last)]
    raw = read("ranks.bin")
    requests(raw, start, stop)
    seen = set()
    pending, neighbours = None, []
    result = []
    for off in range(0, len(raw), 2 * RECORD):
        _, field, step, op, arg, x, n, _, _, caller = struct.unpack_from(">10I", raw, off)
        end = off + RECORD
        if op == LOAD:
            require(not neighbours, "Incomplete packed block")
            require(arg < 3840 and x < 2048 and arg * 2048 + x + n <= 3840 * 2048,
                    "Invalid request")
            hit = struct.unpack_from(">I", raw, end + 32)[0]
            pending = None if hit else (step - 1, arg, start <= field < stop, arg not in seen)
            touched = range(arg, arg + 1 + (x + n - 1) // 2048)
            if events is not None:
                events.append((step - 1, None, touched))
            seen.update(touched)
            neighbours, refreshed = [], set()
            continue

        require(caller in (PACKED_PUT, RAW_PUT), "Unknown cache writer")
        if caller == RAW_PUT:
            require(not neighbours, "Mixed insertion sources")
            pending = None
            continue
        require(pending is not None, "Packed insertion without miss")
        key = (arg & 4095) - 1
        require(0 <= key < 3840 and key not in neighbours, "Invalid packed key")
        if key == pending[1]:
            # The disc stores the requested sector first. The cache inserts it last.
            result.append(Block(*pending, tuple(reversed(neighbours)), frozenset(refreshed)))
            if events is not None:
                events.append((pending[0], key, result[-1].neighbours))
            pending = None
            neighbours = []
            continue

        neighbours.append(key)
        old = struct.unpack_from(">I", raw, off + 1324)[0]
        new = struct.unpack_from(">I", raw, end + 1324)[0]
        require(((new - old) & 0xffffffff) in (0, 1), "Invalid insertion count")
        if old == new:
            # A failed allocation also leaves the count unchanged. Require the
            # original entry (tag, location and sum) at the front on return.
            front = raw[end + 40:end + 48]
            if (int.from_bytes(front[:2], "big") & 4095) == key + 1:
                require(any(raw[i:i + 8] == front for i in range(off + 40, off + 1320, 8)),
                        "Promotion without an existing copy")
                refreshed.add(key)
    require(not neighbours, "Truncated packed block")
    return result


def exposure(read, source, last=None):
    """Find the first demand or independent packed offer for each neighbour."""
    require(0 <= source < 3840, "Invalid source sector")
    events = []
    blocks = recording(read, last, events=events)
    uses = [b for b in blocks if b.key == source]
    require(all(b.neighbours == uses[0].neighbours for b in uses),
            "Source layout changed during recording")
    # Walk backwards so another read of the same row cannot mask dependence
    # on a sector that would be removed from every copy of that row.
    following = {}
    result = []
    for step, key, sectors in reversed(events):
        if key == source:
            result.append(dict(step=step, neighbours={
                k: following.get(k) for k in sectors
            }))
        else:
            for k in sectors:
                following[k] = dict(step=step, event="request" if key is None else "offer",
                                    source=key)
    return list(reversed(result))


def opportunities(recordings, minimum=2, lead=120, width=4, count=3, recurring=False):
    """One vote per recording per candidate. Count every exposure of its source."""
    require(1 <= minimum <= len(recordings) and min(lead, width, count) > 0, "Invalid search")
    sources = defaultdict(list)
    votes = defaultdict(dict)
    for index, blocks in enumerate(recordings):
        previous = None
        for i, block in enumerate(blocks):
            sources[block.key].append(block)
            if not block.timed:
                continue
            if previous is not None:
                distance = block.step - previous.step
                require(distance >= 0, "Updates out of order")
                if (recurring or block.first_request) and 0 < distance <= lead:
                    group = []
                    for future in blocks[i:]:
                        if not future.timed or future.step >= block.step + width:
                            break
                        if ((recurring or future.first_request) and future.key != previous.key
                                and future.key not in previous.neighbours):
                            group.append(future.key)
                    if recurring:
                        group = sorted(set(group))
                    if len(group) >= count:
                        matches = votes[previous.key, tuple(group)].setdefault(index, [])
                        matches.append((previous.step, block.step))
            previous = block

    rows = []
    for (key, group), matches in votes.items():
        if recurring:
            matches = {i: events for i, events in matches.items() if len(events) >= 2}
        if len(matches) < minimum:
            continue
        uses = sources[key]
        require(all(x.neighbours == uses[0].neighbours for x in uses),
                "Recordings use different source layouts")
        common = uses[0].refreshed.intersection(*(x.refreshed for x in uses[1:]))
        if common:
            events = [dict(input=i, read=a, burst=b)
                      for i, pairs in matches.items() for a, b in pairs]
            distances = [event["burst"] - event["read"] for event in events]
            rows.append(dict(source=key, targets=list(group), recordings=len(matches),
                             matches=events,
                             exposures=len(uses), min_lead=min(distances),
                             max_lead=max(distances), always_refreshed=sorted(common),
                             retain=[k for k in uses[0].neighbours if k not in common]))
    return sorted(rows, key=lambda r: (-r["recordings"], -len(r["targets"]), r["source"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    parser.add_argument("--last", type=int, choices=(3600, 4000, 4100),
                        help="Require this length for every input instead of detecting it")
    parser.add_argument("--minimum", type=int, default=2)
    parser.add_argument("--lead", type=int, default=120)
    parser.add_argument("--width", type=int, default=4)
    parser.add_argument("--count", type=int, default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", type=int, help="Audit neighbours of one packed sector")
    mode.add_argument("--recurring", action="store_true",
                        help="Find unordered sets of misses repeated at least twice per matching recording")
    args = parser.parse_args()
    paths = [p.resolve() for p in args.directories]
    require(len(set(paths)) == len(paths), "Duplicate recording directory")
    if args.source is not None:
        report = [exposure(lambda name: (p / name).read_bytes(), args.source, args.last)
                  for p in paths]
    else:
        runs = [recording(lambda name: (p / name).read_bytes(), args.last) for p in paths]
        report = opportunities(runs, args.minimum, args.lead, args.width, args.count,
                               recurring=args.recurring)
    print(json.dumps(report, indent=2))
