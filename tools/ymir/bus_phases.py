"""Compare contiguous phases of an authenticated owner and traffic capture."""
from owner_window import bus_intervals, bus_window


def phase_windows(samples, traffic, reads, pages, pointer, start, stop, cuts, *, exclude=()):
    """Split by interval end field. Each cut belongs to the following phase.

    Samples span [start, stop). Each phase [lo, hi) needs its initial
    owner sample at lo-1 as well as all traffic ending at lo through hi-1.
    Reconcile the whole stream first so no transition can be dropped.
    """
    pages, exclude = tuple(pages), tuple(exclude)
    edges = (start + 1, *cuts, stop)
    if (reads is None or any(type(f) is not int for f in edges)
            or any(l >= h for l, h in zip(edges, edges[1:]))):
        raise ValueError("require read masks and strictly increasing interval edges")
    whole = bus_window(samples, traffic, pages, pointer, start, stop,
                       reads=reads, exclude=exclude)
    offsets = {edges[0]: 0}
    boundaries = set(edges[1:])
    pos = 0
    for end, ops, hits in bus_intervals(traffic, start + 1, stop, table_size=len(pages)):
        pos += 12 + 12 * len(ops) + 8 * len(hits)
        if end + 1 in boundaries:
            offsets[end + 1] = pos
    stride = 12 + len(pages)
    phases = {}
    for lo, hi in zip(edges, edges[1:]):
        a, b = lo - 1 - start, hi - start
        phases[lo, hi] = bus_window(
            memoryview(samples)[a * stride:b * stride],
            memoryview(traffic)[offsets[lo]:offsets[hi]], pages, pointer, lo - 1, hi,
            reads=memoryview(reads)[a * 132:(b - 1) * 132], exclude=exclude)
    if sum(p["writes"] for p in phases.values()) != whole["writes"]:
        raise ValueError("write totals disagree")
    for key in ("intervals", "stores", "changed_bytes", "unchanged_bytes", "endpoint_changes"):
        if sum(p["owners"][key] for p in phases.values()) != whole["owners"][key]:
            raise ValueError(f"phase totals disagree for {key}")
    return whole, phases
