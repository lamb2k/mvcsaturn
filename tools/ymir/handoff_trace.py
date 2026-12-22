"""Audit paired master flip entry and post-cad_flip samples from hand274.

A same-field miss is a timing correlation. A field boundary is independent
of the game's update counter. A completed handoff decision precedes ho_copy.
"""
import argparse
from collections import Counter
import json
from pathlib import Path


def audit(lines):
    counts = Counter()
    history = []
    last_grant = None
    drops = []
    previous = None
    previous_field = None
    entry = None
    for line in lines:
        row = tuple(map(int, line.split()))
        if len(row) != 20 or row[6] not in (0, 1) or row[4]-row[5] not in (0, 1):
            raise ValueError("invalid hand274 sample")
        if entry is None:
            if row[2] != 0:
                raise ValueError("missing flip entry")
            if previous is not None and (row[0] < previous[0] or row[14:] != previous[14:]
                                         or row[4] < previous[4] or row[5] < previous[5]):
                raise ValueError("missing decision or reversed counters")
            entry = row
            continue
        if row[2] != 1 or row[1] != entry[1] or row[0]-entry[0] not in (0, 1):
            raise ValueError("unpaired decision")
        down, up, miss, late, fast, slow = [a-b for a, b in zip(row[14:], entry[14:])]
        if (min(down, up, miss, late, fast, slow) < 0 or miss+late+fast+slow > 1
                or down > miss or up > fast or row[6] != entry[6]+down-up):
            raise ValueError("inconsistent cadence counters")
        same = previous_field == entry[0]
        previous_field = entry[0]
        counts["flips"] += 1
        counts["same_field"] += int(same)
        counts["miss60"] += miss
        counts["miss30"] += late
        counts["hands60"] += fast
        counts["hands30"] += slow
        counts["to60"] += up
        if up:
            history.clear()
        if fast or slow:
            last_grant = entry
        if miss:
            # NTSC VCNT wraps at 263. Only use same-field samples where
            # one scan cycle has been independently checked in cost269.
            scan_delta = None
            if last_grant and last_grant[0] == entry[0] and last_grant[4]+1 == entry[4]:
                scan_delta = (entry[3] - last_grant[3]) % 263
            counts["same_field_miss60"] += int(same)
            history.append(dict(index=counts["flips"], field=entry[0], gf=entry[1],
                                scan=entry[3], same=same, scan_delta=scan_delta, handed=entry[4], done=entry[5]))
        if down:
            drops.append([x for x in history if counts["flips"]-x["index"] < 32])
            history.clear()
        previous = row
        entry = None
    if not previous or entry is not None:
        raise ValueError("empty or partial trace")
    return dict(counts=counts, drops=drops)


def completion_windows(hand, cost):
    """Join 60-mode busy decisions to first observed hand and completion.

    NTSC cost269 samples start at VCNT 232. The callback can report line
    232 twice across a field boundary. Only report fully sampled jobs.
    Times are approximate scanlines, including dispatch and any wait.
    """
    pairs = list(hand)
    audit(pairs)
    decisions = []
    for before, after in zip(pairs[::2], pairs[1::2]):
        entry = list(map(int, before.split()))
        post = list(map(int, after.split()))
        if post[16] > entry[16]:
            decisions.append(entry)

    def stamp(field, scan):
        if not 0 <= scan < 263:
            raise ValueError("bad NTSC line")
        return field * 263 + (scan - 232) % 263

    jobs = {}
    prev = None
    for line in cost:
        sample = list(map(int, line.split()))
        if len(sample) != 12 or sample[4] - sample[5] not in (0, 1):
            raise ValueError("invalid cost269 sample")
        field, scan, _, _, sent, done = sample[:6]
        if prev and scan == 232 and prev[1] == 231 and field == prev[0]:
            if duplicate:
                raise ValueError("duplicate boundary")
            duplicate = True
            continue
        now = stamp(field, scan)
        if prev:
            if now != prev[2] + 1 or sent-prev[3] not in (0, 1) or done-prev[4] not in (0, 1):
                raise ValueError("nonconsecutive cost trace")
            if sent != prev[3]:
                jobs[sent] = [now, None]
            if done != prev[4] and done in jobs:
                jobs[done][1] = now
        duplicate = False
        prev = field, scan, now, sent, done
    if not prev or duplicate:
        raise ValueError("empty or incomplete cost trace")
    for row in decisions:
        if row[4] != row[5] + 1:
            raise ValueError("busy decision without pending work")
        start, finish = jobs.get(row[4], (None, None))
        if finish is None:
            continue
        check = stamp(row[0], row[3])
        if not start-1 <= check <= finish:
            raise ValueError("busy decision outside measured job")
        yield dict(field=row[0], gf=row[1], serial=row[4],
                   available=check-start, completion=finish-start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    for p in parser.parse_args().paths:
        with p.open() as stream:
            print(json.dumps(dict(path=str(p), **audit(stream))))
