"""Measure exact repetitions in time-ordered, request-backed owner changes."""
from collections import Counter
from itertools import pairwise

from slot_recurrence import recurrence


def longest(words, limit):
    """Return (start, stop, period) with exclusive stop, or None.

    Require at least two complete copies. Retain partial trailing copies.
    Prefer more observed events, then shorter period, then earlier start.
    """
    if type(limit) is not int or limit < 1:
        raise ValueError("invalid period limit")
    best = None
    for period in range(1, min(limit, len(words) // 2) + 1):
        start = 0
        for i in range(period, len(words)):
            if words[i] != words[i-period]:
                start = i-period+1
            elif i+1-start >= 2*period:
                candidate = (i+1-start, -period, -start)
                if best is None or candidate > best:
                    best = candidate
    if best is None:
        return None
    length, negative_period, negative_start = best
    return -negative_start, length-negative_start, -negative_period


def measure(samples, limit=32):
    """One verified phase per call. Count arrivals in (first, last].

    Split at invalid contexts, ambiguous same-field order, unconfirmed
    requests and direct moves between slots. No extrapolation to elapsed
    transfer time or cycles outside the observed phase.
    """
    rows = list(samples)
    if len(rows) < 2:
        raise ValueError("missing phase boundaries")
    recurrence(rows)  # Apply the same sample and timeline checks.
    counts = Counter()
    spans = [[]]
    for left, right in pairwise(rows):
        arrivals = [(group, i) for i, group in enumerate(right.owners)
                    if group is not None and left.owners[i] != group]
        if not left.context_ok or not right.context_ok:
            counts["excluded_intervals"] += 1
        elif not arrivals:
            continue
        elif len(arrivals) > 1:
            counts["unordered_arrivals"] += len(arrivals)
        elif left.pending != arrivals[0]:
            counts["unmatched"] += 1
        elif arrivals[0][0] in left.owners:
            counts["relocated"] += 1
        else:
            spans[-1].append((right.field, *arrivals[0]))
            counts["eligible"] += 1
            continue
        if spans[-1]:
            spans.append([])
    result = dict(counts=counts)
    for name, width in (("group", 2), ("destination", 3)):
        best = None
        result[name] = None
        for span in spans:
            words = [event[1:width] for event in span]
            match = longest(words, limit)
            if match is None:
                continue
            start, stop, period = match
            first, last = span[start][0], span[stop-1][0]
            rank = (stop-start, -period, -first)
            if best is None or rank > best:
                best = rank
                result[name] = dict(first=first, last=last, arrivals=stop-start,
                                    period=period, copies=(stop-start)//period,
                                    pattern=words[start:start+period])
    return result
