"""Join complete return-to-load instruction spans to verified timing rows."""


def spans(events, instructions):
    """Pass only return (5) and load (8) events for a complete window.

    Index by the count observed at load. A return and its corresponding
    load need not occur in the same field. Both CPU observations must
    agree at each endpoint. The slave PC is sampled on master callbacks.
    """
    def checked(row, width):
        if len(row) != width or any(type(n) is not int or not 0 <= n < 2**32 for n in row):
            raise ValueError("invalid dispatch observation")
        return tuple(row)

    stream = iter(instructions)
    prior = -1
    result = {}
    start = None
    for event in events:
        event = checked(event, 15)
        if event[6] <= prior:
            raise ValueError("nonmonotone callback")
        prior = event[6]
        if start is None:
            if event[3] != 5:
                raise ValueError("missing interrupt return")
            start = event
            continue
        if event[3] != 8 or event[9] in result:
            raise ValueError("invalid queue load")
        endpoints = (start[4], event[4])
        if endpoints[0] == endpoints[1]:
            raise ValueError("indistinguishable dispatch endpoints")
        path = []
        field = start[1]
        for serial in range(start[6], event[6]+1):
            row = checked(next(stream, ()), 6)
            if row[0] != serial or not field <= row[1] <= event[1]:
                raise ValueError("instruction discontinuity")
            if start[6] < serial < event[6] and row[2] in endpoints:
                raise ValueError("unreported dispatch endpoint")
            field = row[1]
            path.append(row)
        for ref, row in ((start, path[0]), (event, path[-1])):
            if row != tuple(ref[i] for i in (6, 1, 4, 7, 11, 14)):
                raise ValueError("dispatch endpoint mismatch")
        result[event[9]] = path
        start = None
    sentinel = object()
    if start is not None or not result or next(stream, sentinel) is not sentinel:
        raise ValueError("unmatched dispatch records")
    return result
