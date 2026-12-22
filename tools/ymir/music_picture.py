"""Join source music mismatches to display intervals on the same capture."""
from bisect import bisect_right
from itertools import groupby

from music_overlap import stream_samples
from picture_edges import summarize


def compare(samples, payload, rows, pins, *, first, minimum=8):
    """Require key-on by the opening boundary. Intervals use [start, stop).

    One stereo pair advances the callback clock once. Classify a tick
    advance before considering any picture changes on the same interval.
    No statement about audible output follows from source mismatches.
    """
    if any("playfield" not in r for r in rows):
        raise ValueError("missing playfield hash")
    summarize(rows, minimum=minimum)
    clock = [r["pcm_frames"] for r in rows]
    if (type(first) is not int or not 0 <= first <= clock[0]
            or any(type(c) is not int for c in clock)
            or any(a >= b for a, b in zip(clock, clock[1:]))
            or list(pins) != [(r["field"], r["pcm_frames"]) for r in rows]):
        raise ValueError("inconsistent music clock")
    names = ("tick", "picture_only", "short_hold", "long_hold")
    totals = {name: dict(intervals=0, pairs=0, mismatches=0, previous_lap=0)
              for name in names}

    def label(i):
        a, b = rows[i], rows[i+1]
        if a["tick"] != b["tick"]:
            return "tick"
        if any(a[k] != b[k] for k in ("pixels", "playfield", "spriteHash")):
            return "picture_only"
        return "short_hold"

    classes = []
    for name, indices in groupby(range(len(rows)-1), label):
        n = sum(1 for _ in indices)
        if name == "short_hold" and n >= minimum:
            name = "long_hold"
        start = len(classes)
        totals[name]["intervals"] += n
        totals[name]["pairs"] += clock[start+n] - clock[start]
        classes.extend([name]*n)

    def record(callback, old):
        if callback >= clock[0]:
            target = totals[classes[bisect_right(clock, callback)-1]]
            target["mismatches"] += 1
            target["previous_lap"] += int(old)

    full = stream_samples(samples, payload, first=first, stop=clock[-1], on_error=record)
    return dict(from_key_on=full, active=totals)
