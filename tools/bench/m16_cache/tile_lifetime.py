"""Retrospective M17 host test for the two pinned openings (510/511).

Keep the recorded lookup order. Assume immediate successful prefetch from an
earlier live MVT6 owner. Suppress a recorded upload if its key is now resident.
A displaced hit has unknown refill cost and content, so flag it and continue
without guessing a refill. No decoder, timing, display or negative-cache model.
The last commit before release is an offline upper bound, not a live trigger.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from compare import require, step_records
from fighter_pool import encoded_ranges
from opening_tiles import KEYS
from tile_index import BASE, CAPACITY, STRIDE, events

# Previously resident keys lost to the shifted replacement hand on 510/511.
GUARD = (0x16957, 0x16969, 0x16973, 0x16967, 0x1696F, 0x16964)


class Pool:
    """Clock sweep from sat_tilecache.c. Each stamp is a picture, not a field."""
    def __init__(self, capacity=CAPACITY):
        self.keys = [None] * capacity
        self.stamps = [0] * capacity
        self.live = {}
        self.stamp = self.previous = self.hand = 0

    def advance(self, op):
        if op == "frame":
            self.stamp += 1
            require(self.stamp < 65536, "Stamp wrap outside model")
        elif op == "commit":
            self.previous = self.stamp
        elif op == "abandon":
            self.stamps = [self.previous if t == self.stamp else t for t in self.stamps]

    def touch(self, key, hold=0):
        slot = self.live.get(key)
        if slot is None:
            return False
        if not hold:
            self.stamps[slot] = self.stamp
        elif self.stamps[slot] != self.stamp:
            self.stamps[slot] = max(self.stamps[slot], self.stamp + hold)
        return True

    def install(self, key, hold=0):
        require(key not in self.live, "Duplicate upload")
        for _ in self.keys:
            slot = self.hand
            self.hand = (slot + 1) % len(self.keys)
            stamp = self.stamps[slot]
            if stamp >= self.stamp or (self.previous and stamp == self.previous):
                continue
            old = self.keys[slot]
            if old is not None:
                del self.live[old]
            self.keys[slot] = key
            self.live[key] = slot
            self.stamps[slot] = self.stamp + hold
            return slot, old
        raise ValueError("No eligible slot")


def replay(raw, start, stop, plan, hold=4):
    """plan maps commit fields to ordered, distinct keys. Replay from boot."""
    targets = [k for keys in plan.values() for k in keys]
    require(0 < start < stop and 0 <= hold < 65536 and
            len(targets) == len(set(targets)) and
            all(0 < f < start for f in plan), "Invalid prefetch plan")
    targets = set(targets)
    stock, test = Pool(), Pool()
    applied = set()
    counts = Counter()
    lost = Counter()
    first = {}
    lookup = fetching = None
    new_hit = False
    for f, op, k, arg in events(raw):
        if f >= stop:
            break
        if op == "init":
            require((k, arg) == (BASE, CAPACITY) and not applied, "Unexpected cache init")
            stock, test = Pool(), Pool()
            lookup = fetching = None
        elif op in ("frame", "commit", "abandon"):
            stock.advance(op)
            test.advance(op)
            if op == "commit" and f in plan:
                require(f not in applied, "Ambiguous commit field")
                applied.add(f)
                for key in plan[f]:
                    if test.touch(key, hold):
                        counts["prefetch_hits"] += 1
                    else:
                        _, old = test.install(key, hold)
                        counts["prefetch_puts"] += 1
                        counts["prefetch_replacements"] += old is not None
        elif op in ("look", "inline"):
            hit = stock.touch(k)
            if op == "inline":
                require(hit and stock.live[k] == arg, "Wrong baseline inline slot")
            lookup = None if hit else k
            fetching = None
            new_hit = test.touch(k)
            if f >= start and k in targets:
                counts["target_lookups"] += 1
                counts["target_hits"] += new_hit
            if hit and not new_hit:
                lost[k] += 1
                first.setdefault(k, f)
        elif op == "fetch":
            require(lookup == k and fetching is None, "Unexpected baseline fetch")
            fetching = k
            if new_hit and f >= start:
                counts["avoided_fetches"] += 1
        elif op == "put":
            require(fetching is not None, "Orphan upload")
            slot, victim = stock.install(fetching)
            require(k == BASE + STRIDE * slot, "Baseline replacement differs")
            counts["verified_puts"] += 1
            if new_hit:
                counts["suppressed_puts"] += 1
            else:
                new_slot, old = test.install(fetching)
                counts["moved_puts"] += new_slot != slot
                counts["changed_victims"] += old != victim
            fetching = lookup = None
    require(f >= stop and set(plan) == applied, "Incomplete stream or missing commit")
    return dict(hold=hold, targets=len(targets), **counts,
                displaced_hits=sum(lost.values()),
                displaced=[dict(key=key, first=first[key], count=lost[key])
                           for key in sorted(lost)])


def lifetime(log, reg):
    """First complete residency of this region in the recorded slot table."""
    slot = ready = None
    for line in log.decode("ascii").splitlines():
        row = re.match(r"\s*f (\d+) \S+ slot (\d+) (.*?) -> (.*)", line)
        if not row:
            continue
        field, index, before, after = row.groups()
        marker = f"2 reg {reg}"
        if slot is None and after.startswith(marker + " "):
            slot, ready = index, int(field)
        elif slot == index and before == marker:
            return ready, int(field)
    raise ValueError("Missing live owner or release")


def report(read, get):
    fields, _ = step_records(read("step.tsv"), 4000)
    raw = read("slots.bin")
    commits = []
    for f, op, _, _ in events(raw):
        if f >= fields[5]:
            break
        if op == "commit":
            commits.append(f)
    owners = {}
    plan = {}
    for reg, name in ((1, "MX09.BIN"), (21, "MX32.BIN")):
        ready, release = lifetime(read("ev.txt"), reg)
        eligible = [f for f in commits if ready < f < release]
        require(eligible and release < fields[5], "No pre-fight owner window")
        commit = eligible[-1]
        source = encoded_ranges(get(name))
        keys = tuple(k for k in KEYS if k in source)
        require(commit not in plan and keys, "Invalid commit or key set")
        if reg == 21:
            require(all(k in source for k in GUARD), "Guard key unavailable")
        owners[name] = dict(ready=ready, release=release, commit=commit, keys=keys)
        plan[commit] = keys
    require(sorted(k for keys in plan.values() for k in keys) == sorted(KEYS),
            "Missing or overlapping sources")
    guarded = dict(plan)
    guarded[owners["MX32.BIN"]["commit"]] += GUARD
    args = raw, fields[5], fields[4000]
    return dict(owners=owners, plain=replay(*args, plan, 0),
                held=replay(*args, plan), guarded=replay(*args, guarded))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("packs", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(lambda k: (args.capture / k).read_bytes(),
                            lambda k: (args.packs / k).read_bytes()), indent=2))
