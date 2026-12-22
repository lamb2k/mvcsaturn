"""Join previously authenticated display, music and effect observations."""
from bisect import bisect_left

from picture_edges import summarize


def window(rows, errors, starts, first, last):
    """Use [first,last) for starts and callback time, (first,last] for deltas.

    errors contains absolute mismatching callback indices. starts comes from
    music_overlap.effect_starts. The caller must verify common provenance.
    """
    if type(first) is not int or type(last) is not int or last <= first:
        raise ValueError("invalid boundaries")
    summarize(rows)
    errors = tuple(errors)
    for key in ("tiles", "scroll_missing"):
        counts = [r.get(key) for r in rows]
        if (any(type(n) is not int or n < 0 for n in counts)
                or any(b < a for a, b in zip(counts, counts[1:]))):
            raise ValueError("invalid miss counter")
    base = rows[0]["field"]
    if not base <= first < last <= rows[-1]["field"]:
        raise ValueError("outside capture")
    clocks = [r["pcm_frames"] for r in rows]
    if (any(type(c) is not int or c < 0 for c in clocks)
            or any(b-a not in (737, 738) for a, b in zip(clocks, clocks[1:]))):
        raise ValueError("bad sample clock")
    if (any(type(i) is not int or not clocks[0] <= i < clocks[-1] for i in errors)
            or any(i >= j for i, j in zip(errors, errors[1:]))):
        raise ValueError("bad music callback")
    late = []
    for event in starts:
        f = event["field"]
        if (type(f) is not int or not base <= f < rows[-1]["field"]
                or not clocks[f-base] <= event["sample"] <= clocks[f-base+1]
                or event["start"] - event["due"] != len(event["misses"])):
            raise ValueError("inconsistent effect start")
        if first <= f < last and event["misses"]:
            late.append((f, event["clip"], len(event["misses"])))
    part = rows[first-base:last-base+1]
    a, b = part[0], part[-1]
    changes = {k: sum(x[k] != y[k] for x, y in zip(part, part[1:]))
               for k in ("spriteHash", "playfield", "pixels")}
    misses = []
    for x, y in zip(part, part[1:]):
        for key in ("tiles", "scroll_missing"):
            delta = y[key] - x[key]
            if delta:
                misses.append((y["field"], key, delta))
    return dict(ticks=b["tick"]-a["tick"], changes=changes, misses=misses,
                pairs=b["pcm_frames"]-a["pcm_frames"], late=late,
                music_errors=bisect_left(errors, b["pcm_frames"])
                - bisect_left(errors, a["pcm_frames"]))
