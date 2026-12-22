"""Intersect previously validated slave loader calls with sampled NTSC fields.

Call duration includes waits. No statement about bus utilization is possible.
Keep the input stream continuous across checkpoints, including pending calls.
"""
from collections import Counter
from dataclasses import dataclass


def overlap_totals(windows, activity):
    """Count activity in nonoverlapping windows, on one integer clock.

    Each stream contains ordered (start, stop, label) triples. Missing
    activity is reported under None. A span crossing multiple windows
    contributes only its intersection with each. Exhaust both streams
    so a malformed trailing interval cannot go unnoticed.
    """
    def checked(stream):
        previous = 0
        for start, stop, label in stream:
            if (type(start) is not int or type(stop) is not int
                    or not previous <= start <= stop or label is None):
                raise ValueError("invalid or overlapping span")
            previous = stop
            if start < stop:
                yield start, stop, label

    spans = checked(activity)
    current = next(spans, None)
    result = Counter()
    for left, right, window in checked(windows):
        uncovered = right - left
        while current is not None and current[0] < right:
            start, stop, label = current
            duration = min(stop, right) - max(start, left)
            if duration > 0:
                result[window, label] += duration
                uncovered -= duration
            if stop > right:
                break
            current = next(spans, None)
        if uncovered:
            result[window, None] += uncovered
    for _ in spans:
        pass
    return result


def match_returns(windows, returns, first, stop):
    """Pair sampled requests with file transactions by final read field.

    Supply a single file's ordered [start, end) request windows, including
    clipped runs, and the last read field of each closed transaction.
    Sample stop is available to verify the end of the preceding interval.
    A window touching first or extending past stop has uncertain coverage.
    Return index pairs for interior matches and separately count excluded
    transactions. The caller must still check sectors and destinations.
    """
    if type(first) is not int or type(stop) is not int or not 0 <= first < stop:
        raise ValueError("invalid observation window")
    ends = list(returns)
    previous = 0
    for field in ends:
        if type(field) is not int or field < previous:
            raise ValueError("invalid return field")
        previous = field
    excluded = Counter()
    pairs = []
    i = 0
    while i < len(ends) and ends[i] < first:
        i += 1
    excluded['before'] = i
    previous = first
    for j, (a, b) in enumerate(windows):
        if (type(a) is not int or type(b) is not int or
                not previous <= a < b <= stop+1):
            raise ValueError("invalid sampled request")
        previous = b
        if i < len(ends) and ends[i] < a:
            raise ValueError("return outside sampled request")
        start = i
        while i < len(ends) and ends[i] < min(b, stop):
            i += 1
        if i-start > 1:
            raise ValueError("multiple returns for sampled request")
        if a == first or b > stop:
            excluded['clipped_windows'] += 1
            excluded['clipped_returns'] += i-start
        elif i == start:
            raise ValueError("missing return for sampled request")
        else:
            pairs.append((j, start))
    if i < len(ends) and ends[i] < stop:
        raise ValueError("return after last sampled request")
    excluded['after'] = len(ends)-i
    return pairs, excluded


@dataclass(frozen=True)
class PendingRead:
    """One already matched request. All times use absolute scanlines."""
    first: int
    stop: int
    opened: int
    issued: int
    returned: int

    def split(self, left, right):
        """Partition observed pending time, clipping each span to [left, right).

        The final span ends at the next sample. Actual ownership can change
        earlier. Never infer display time or treat the tail as idle time.
        """
        times = (self.first, self.stop, self.opened, self.issued, self.returned, left, right)
        if (any(type(t) is not int or t < 0 for t in times)
                or not self.first < self.stop or left >= right
                or not self.opened <= self.issued <= self.returned <= self.stop):
            raise ValueError("invalid pending interval")
        a, b = max(left, self.first), min(right, self.stop)
        if a >= b:
            return Counter()
        result = Counter()
        for key, end in (("before_open", self.opened), ("before_read", self.issued),
                         ("read", self.returned), ("after_return", self.stop)):
            edge = max(a, min(end, b))
            result[key] = edge - a
            a = edge
        return result


def paired(events, *, clipped_from=None):
    """Yield (begin, end) events in record order, even at equal timestamps."""
    pending = None
    last = -1
    for event in events:
        if event.stamp < last:
            raise ValueError("backward loader clock")
        last = event.stamp
        if event.state == "begin":
            if pending is not None:
                raise ValueError("nested loader call")
            pending = event
        elif (event.state == "end" and pending is not None and
              (event.pc, event.op) == (pending.pr, pending.op)):
            yield pending, event
            pending = None
        else:
            raise ValueError("unexpected loader return")
    if ((pending is not None) != (clipped_from is not None) or
            (pending is not None and pending.stamp < clipped_from)):
        raise ValueError("unexpected final loader state")


def partition(calls, first, stop, *, split_polls=False):
    """Yield one Counter per field in [first, stop), indexed by operation.

    Expects a verified capture covering the window, including both endpoints
    of any call straddling it. Uncovered time can include asynchronous work.
    A file is identified by its open event, never just by a field number.
    With split_polls, append the return code to poll keys only. The code
    describes the entire call, even for intervals before its return.
    """
    if type(first) is not int or type(stop) is not int or not 0 <= first < stop:
        raise ValueError("empty or invalid interval")
    field = first
    totals = Counter()
    previous = -1
    owner = None
    for a, b in calls:
        if a.stamp < previous or b.stamp < a.stamp:
            raise ValueError("overlapping loader calls")
        previous = b.stamp
        if a.op == 0:
            owner = a.name if b.result > 0 else None
        start = max(first * 263, a.stamp)
        end = min(stop * 263, b.stamp)
        while start < end:
            if owner is None:
                raise ValueError("unknown file owner in interval")
            while field < start // 263:
                yield field, totals
                field += 1
                totals = Counter()
            boundary = min(end, (field + 1) * 263)
            key = (owner, a.op, b.result) if split_polls and a.op == 5 else (owner, a.op)
            totals[key] += boundary - start
            start = boundary
        if a.op == 2:
            owner = None
    while field < stop:
        yield field, totals
        field += 1
        totals = Counter()
