"""Separate first picture-signal change from the next published tick.

Supply a contiguous sample stream. A missing picture comparison breaks
the hold. Multiple holds may share the same next tick.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    field: int
    tick: int
    picture_changed: bool | None  # Compared with preceding field
    request: tuple | None


def recoveries(samples, minimum=8):
    if type(minimum) is not int or minimum < 1:
        raise ValueError("invalid minimum hold")
    result = []
    start = previous = None
    pending = []
    clipped = True
    for row in samples:
        if (type(row.field) is not int or row.field < 0 or type(row.tick) is not int
                or row.tick < 0 or type(row.picture_changed) not in (bool, type(None))
                or (row.request is not None and (not isinstance(row.request, tuple)
                                                or not row.request))):
            raise ValueError("invalid sample")
        if previous is None:
            previous = start = row
            continue
        if row.field != previous.field + 1 or row.tick < previous.tick:
            raise ValueError("sample gap or tick reversal")
        moved = row.tick != previous.tick
        if moved or row.picture_changed is not False:
            if previous.field - start.field >= minimum:
                observed = row.picture_changed is not None
                item = dict(first=start.field, last=previous.field, left_clipped=clipped,
                            exit=row.field if observed else None,
                            picture=row.picture_changed, tick=None, request=None)
                if observed:
                    item["request"] = ("clear" if row.request is None else
                                       "same" if row.request == previous.request else "new")
                    pending.append(item)
                result.append(item)
            clipped = row.picture_changed is None and not moved
            start = row
        if moved:
            for item in pending:
                item["tick"] = row.field
            pending.clear()
        previous = row
    if previous is not None and previous.field - start.field >= minimum:
        result.append(dict(first=start.field, last=previous.field, left_clipped=clipped,
                           exit=None, picture=None, tick=None, request=None))
    return result


def recovery_windows(samples, minimum=8):
    """Disjoint [first changed picture, next tick) windows, by field.

    Count the closing interval once. The left endpoint is the first
    qualifying exit in a constant-tick period. A missing picture delta
    breaks a hold but does not erase a previously observed exit when
    tick observations remain continuous.
    """
    windows = []
    for hold in recoveries(samples, minimum):
        left, right = hold["exit"], hold["tick"]
        if hold["left_clipped"] or right is None or left == right:
            continue
        if not windows or windows[-1][1] != right:
            windows.append((left, right))
    return windows
