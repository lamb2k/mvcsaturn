# SPDX-License-Identifier: MIT
# Copyright (c) 2026 SH2ZAM Contributors.
"""Offline SH-2 free-running timer analysis for field-aligned captures.

Supply consecutive (field, counter) pairs from one CPU and a calibrated
inclusive range of ticks per field. The counter must advance less than
65536 ticks per field without resets. Extra full wraps are undetectable.
Absolute times start at the first sample. Events use the field containing
them and require the following boundary. Sample resolution limits accuracy.
"""


def timeline(samples, minimum, maximum):
    if not 0 < minimum <= maximum < 65536:
        raise ValueError("invalid field period")
    origin, absolute = {}, {}
    last = None
    for field, timer in samples:
        if not 0 <= timer <= 65535:
            raise ValueError("bad FRT")
        if last is None:
            absolute[field] = 0
        else:
            step = (timer - origin[last]) & 65535
            if field != last + 1 or not minimum <= step <= maximum:
                raise ValueError("field clock discontinuity")
            absolute[field] = absolute[last] + step
        origin[field] = timer
        last = field
    if len(origin) < 2:
        raise ValueError("short trace")
    return origin, absolute


def event_time(clocks, field, timer, prior=0):
    """Resolve a raw timer sample, allowing ties at a field boundary."""
    origin, absolute = clocks
    if field not in origin or field + 1 not in origin or not 0 <= timer <= 65535:
        raise ValueError("event outside clock")
    at = absolute[field] + ((timer - origin[field]) & 65535)
    if at < prior or at > absolute[field + 1]:
        raise ValueError("bad event phase")
    return at


def occupancy(clock, spans, start, end):
    """Clip ordered, disjoint (begin_tick, end_tick, label) spans to [start,end).

    clock is the absolute map from timeline(). Include the entire trace
    to validate ordering even outside the requested field window.
    """
    return occupancy_many(clock, spans, [(start, end)])[0]


def occupancy_many(clock, spans, windows):
    """Attribute waits to sorted, disjoint field intervals in a single pass.

    Each span contributes once per intersecting window. Exclude uncovered time.
    Validate even spans after the last window. Both streams may be generators.
    """
    result = []
    prior = None
    for start, end in windows:
        if (start not in clock or end not in clock or end <= start
                or (prior is not None and start < prior)):
            raise ValueError("invalid or overlapping field windows")
        result.append(dict(start=start, end=end, calls=0, ticks={},
                           elapsed=clock[end] - clock[start]))
        prior = end

    limit = max(clock.values())
    i = previous = 0
    for begin, finish, label in spans:
        if not previous <= begin <= finish <= limit:
            raise ValueError("overlapping or invalid spans")
        previous = finish
        while i < len(result) and clock[result[i]["end"]] <= begin:
            i += 1
        j = i
        while j < len(result) and clock[result[j]["start"]] < finish:
            row = result[j]
            duration = min(finish, clock[row["end"]]) - max(begin, clock[row["start"]])
            if duration > 0:
                ticks = row["ticks"]
                ticks[label] = ticks.get(label, 0) + duration
                row["calls"] += 1
            j += 1
    for row in result:
        fields = row["end"] - row["start"]
        row["equivalent_fields"] = fields * sum(row["ticks"].values()) / row["elapsed"]
    return result
