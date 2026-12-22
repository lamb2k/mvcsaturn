"""Describe observed display changes between consecutive sampled tick edges.

Each window includes the opening edge and excludes the closing edge.
No claim about which update produced a picture or what should have moved.
"""
from collections import Counter


def windows(rows):
    """Accept one contiguous range. None means an unavailable middle-band delta."""
    previous = None
    start = None
    for row in rows:
        field, tick, middle, sprite = (row[k] for k in
                                      ("field", "tick", "middle", "spriteHash"))
        if any(type(n) is not int or n < 0 for n in (field, tick, sprite)):
            raise ValueError("invalid sample")
        if sprite >= 2**64 or (middle is not None and type(middle) is not bool):
            raise ValueError("invalid display evidence")
        if previous is not None:
            if field != previous["field"] + 1 or tick < previous["tick"]:
                raise ValueError("field gap or tick reset")
            step = tick - previous["tick"]
            if step:
                if start is not None:
                    yield dict(first=start, stop=field, steps=(opening, step),
                               missing=missing, first_middle=first_middle,
                               middle_changes=changes, sprite_changes=sprites)
                start, opening = field, step
                changes = sprites = missing = 0
                first_middle = None
            if start is not None:
                missing += middle is None
                changes += middle is True
                sprites += sprite != previous["spriteHash"]
                if middle and first_middle is None:
                    first_middle = field - start
        previous = row


def describe(rows):
    """Report incomplete evidence separately. Exclude partial outer windows."""
    counts = Counter()
    delays = Counter()
    longest = None
    for w in windows(rows):
        counts["bounded"] += 1
        if w["steps"] != (1, 1):
            counts["multiple_steps"] += 1
            continue
        if w["missing"]:
            counts["missing_delta"] += 1
            continue
        counts["eligible"] += 1
        if w["first_middle"] is None:
            counts["unchanged_middle"] += 1
            counts["unchanged_middle_new_buffer"] += bool(w["sprite_changes"])
            if longest is None or w["stop"] - w["first"] > longest["stop"] - longest["first"]:
                longest = w
        else:
            delays[w["first_middle"]] += 1
    return dict(counts=dict(counts), first_change_offsets=dict(sorted(delays.items())),
                longest_unchanged=longest)
