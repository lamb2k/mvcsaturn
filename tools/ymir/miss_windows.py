"""Plan captures from validated field deltas. No visible-defect verdict."""
from collections import deque


def windows(rows, *, horizon=60):
    """Consume (field, cumulative misses, changed middle pixels or None).

    The first row is a baseline. None marks an unavailable comparison,
    including the first field after a restore. Never bridge that boundary.
    Group increments sharing a next middle change and keep one prior field.
    """
    if type(horizon) is not int or horizon < 0:
        raise ValueError("invalid horizon")
    pending = deque()
    result = []
    previous = None

    def finish(last, reason):
        if pending:
            result.append(dict(first=pending[0][0]-1, last=last, reason=reason,
                               events=list(pending), misses=sum(n for _, n in pending)))
            pending.clear()

    for field, count, pixels in rows:
        if (type(field) is not int or field < 0 or type(count) is not int or count < 0
                or (pixels is not None and (type(pixels) is not int or pixels < 0))):
            raise ValueError("invalid field sample")
        if previous is not None:
            prior, old = previous
            if field != prior+1 or count < old:
                raise ValueError("field gap or counter reset")
            if pixels is None:
                finish(prior, "boundary")
            if count > old:
                pending.append((field, count-old))
            if pixels is None:
                finish(field, "unknown_delta")
            elif pixels:
                finish(field, "change")
            elif pending and field-pending[0][0] == horizon:
                start, n = pending.popleft()
                result.append(dict(first=start-1, last=field, reason="limit",
                                   events=[(start, n)], misses=n))
        previous = field, count
    if previous is None:
        raise ValueError("missing baseline")
    finish(previous[0], "end")
    return result
