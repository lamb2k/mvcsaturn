"""Plan a minimal relabeling of cold overlay thunks for a private relink.

Use the resulting function order when generating dispatch and linking all
callers. This does not rewrite game code or prove that a move is safe.
"""

from copy import deepcopy


def _rows(groups):
    rows = []
    seen = set()
    for i, g in enumerate(groups):
        if g.get("type") == "hot":
            raise ValueError("hot copies require their own index audit")
        if len(g["funcs"]) != len(g["offs"]):
            raise ValueError("function/offset count mismatch")
        for key, off in zip(g["funcs"], g["offs"]):
            # Dispatch IDs are opaque. Only SH-2 entry offsets need alignment.
            if type(key) is not int or not 0 <= key < 1 << 22 or key in seen:
                raise ValueError("invalid or duplicate function")
            if type(off) is not int or off % 2 or not 0 <= off < min(g["obj"], 65536):
                raise ValueError("invalid function offset")
            rows.append((key, i, off))
            seen.add(key)
    if not 0 < len(rows) < 65536:
        raise ValueError("function count outside u16 range")
    return rows


def plan_order(before, proposed):
    """Keep every old ordinal still inside its function's new group.

    The linker fixes group boundaries by count. A key outside its new
    interval must move. Filling just those holes reaches that lower bound.
    Offsets travel with keys and refer to the proposed code layout.
    """
    old = _rows(before)
    new = _rows(proposed)
    if len(before) != len(proposed) or {x for x, _, _ in old} != {x for x, _, _ in new}:
        raise ValueError("group count or function set changed")
    output = deepcopy(proposed)
    start = 0
    changes = {}
    original = {key: i for i, (key, _, _) in enumerate(old)}
    for g in output:
        offsets = dict(zip(g["funcs"], g["offs"]))
        stop = start + len(offsets)
        spare = iter(sorted((k for k in offsets if not start <= original[k] < stop),
                            key=original.get))
        keys = []
        for i in range(start, stop):
            key = old[i][0]
            if key not in offsets:
                key = next(spare)
                changes[key] = (original[key], i)
            keys.append(key)
        g["funcs"] = keys
        g["offs"] = [offsets[k] for k in keys]
        start = stop
    return output, changes
