"""Trace the later requests supplied by each packed read on the original route."""
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
import struct

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, RECORD, require, requests
from retain_sector import BASES, SLOTS, span


@dataclass
class Fill:
    primary: int
    update: int
    offers: dict = field(default_factory=dict)
    users: list = field(default_factory=list)
    window: tuple = field(default=(), compare=False)
    other_window: bool = field(default=False, compare=False)


def history(read, after_music):
    from compare import step_records
    from park_check import music
    steps = read("step.tsv")
    fields, _ = step_records(steps, len(steps.splitlines())-2)
    start = music(read, fields[0]) if after_music else fields[0]
    return trace(read("ranks.bin"), fields[4000], start=start)


def trace(data, stop, *, start=0):
    requests(data, 0, stop)
    fills, latest = [], {}
    pending = current = None
    for at in range(0, len(data), 2*RECORD):
        _, t, step, op, arg, off, n, _, _, caller = struct.unpack_from(">10I", data, at)
        if t >= stop:
            break
        if op == LOAD:
            require(current is None, "Incomplete packed insertion")
            pending = None
            if not struct.unpack_from(">I", data, at+RECORD+32)[0]:
                if off+n <= 2048:
                    pending = Fill(arg, step-1, window=(arg, off, n))
                continue
            for key in range(arg, arg+1+(off+n-1)//2048):
                if key in latest:
                    latest[key].users.append((step-1, key, off+n <= 2048))
                    if latest[key].window != (arg, off, n):
                        latest[key].other_window = True
            continue
        key = (arg & 4095)-1
        before = struct.unpack_from(">I", data, at+1324)[0]
        after = struct.unpack_from(">I", data, at+RECORD+1324)[0]
        delta = (after-before) & 0xffffffff
        require(delta in (0, 1), "Bad insertion counter")
        if delta:
            latest.pop(key, None)
        if caller == RAW_PUT:
            require(current is None, "Mixed insertion")
            pending = None
            continue
        require(caller == PACKED_PUT and pending is not None, "Unmatched packed write")
        current = pending
        current.offers[key] = arg
        if delta:
            latest[key] = current
        if current.primary == key:
            if t >= start:
                fills.append(current)
            pending = current = None
    require(current is None, "Open final block")
    return fills


def costs(fills, plan):
    """Omit each eligible fill. Never seed a later copy from an omitted block."""
    saved, skips, risk = set(), [], []
    for block in fills:
        if block.primary in saved:
            skips.append((block.update, block.primary))
            exposed = set()
            for update, key, single in block.users:
                if (key not in saved or not single) and key not in exposed:
                    risk.append((block.update, block.primary, update, key))
                    exposed.add(key)
        else:
            saved.update(k for k, tag in block.offers.items() if k in plan and tag == plan[k][0])
    return skips, risk


def optimize(histories, original):
    """Try companion keys and same-update pairs on the training routes."""
    require(len(histories) == 3 and all(histories), "Expected three training histories")
    votes, tags = Counter(), {}
    for history in histories:
        seen = set()
        for block in history:
            for k, tag in block.offers.items():
                require((tag & 4095) == k+1 and 0 < tag <= 65535, "Bad sector tag")
                if k in tags and tag != tags[k]:
                    tags[k] = None
                else:
                    tags[k] = tag
            seen.update(block.offers)
        votes.update(seen)
    def layout(keys):
        free = [n*2048 for _, _, n in SLOTS]
        plan = {}
        for k in sorted(keys, key=lambda v: (-span(tags[v]), v)):
            tag = tags[k]
            for j, (index, start, length) in enumerate(SLOTS):
                if span(tag) <= free[j]:
                    plan[k] = (tag, BASES[index]+start+length*2048-free[j], index)
                    free[j] -= span(tag)
                    break
            else:
                return None
        return plan
    def score(plan):
        metrics = [costs(seq, plan) for seq in histories]
        nets = [len(a)-len(b) for a, b in metrics]
        return min(nets), sum(nets), -sum(len(b) for _, b in metrics), -len(plan)
    # A pair read together and consumed together on every route is
    # eligible for a joint swap even if an earlier swap removed its head.
    pairs = Counter()
    for seq in histories:
        seen, found = set(), set()
        for block in seq:
            k = block.primary
            for step, key, single in block.users:
                if (k in original and key != k and single and step == block.update
                        and key in seen and k in seen and tags[key] and tags[k]):
                    found.add((k, key))
            seen.update(block.offers)
        pairs.update(found)
    together = [{k, key} for (k, key), n in sorted(pairs.items()) if n == len(histories)]
    best = {k for k in original if tags.get(k) and votes[k] >= 2}
    plan = layout(best)
    require(plan, "No initial layout")
    rank = score(plan)
    while True:
        candidates = set()
        for seq in histories:
            _, risk = costs(seq, plan)
            candidates.update(k for _, _, _, k in risk)
        candidates = sorted(k for k in candidates - best if votes[k]>=2 and tags[k])
        pick = None
        for add in [set()] + [{k} for k in candidates] + together:
            drops = [()] + [(x,) for x in sorted(best-add)]
            if len(add) == 2:
                drops.extend(combinations(sorted(best-add), 2))
            for drop in drops:
                keys = (best-set(drop)) | add
                trial = layout(keys)
                if trial and (new := score(trial)) > rank:
                    rank, pick = new, trial
        if not pick:
            return plan
        plan, best = pick, set(pick)
