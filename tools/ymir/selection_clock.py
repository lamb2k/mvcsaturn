"""Join cold selection bot requests to delivered edges in an MVC1539 probe.

The bot samples the game counter once per field. Several IRQs may run
between samples. A skipped count need not mean a missing controller read.
"""
from dataclasses import dataclass

from irq_events import INPUT_BYTES


@dataclass(frozen=True)
class Edge:
    request: int
    field: int
    sampled: int
    word: int
    stored_field: int
    delivered: int


def opening(fields, pads, calls, published, reads, *, first=1750, last=2300):
    """Return missed sampler counts and paired request/delivery transitions.

    Use the complete pre-field rows and pads.bin tuples starting before the
    bot wakes, plus validated queued_publications, publications and
    verify_loads results. Require a closed P1-only selection window with
    neutral input at both ends. This checks edge order, not SMPC causality.
    """
    if not 0 < first < last < 65535:
        raise ValueError("invalid selection window")
    counts = range(first, last + 1)
    if not all(g in calls and g in published for g in counts):
        raise ValueError("missing input delivery")
    loads = iter(reads)
    for g in counts:
        for offset in INPUT_BYTES:
            row = next(loads, None)
            word = published[g][2 + (offset >> 4)]
            byte = (word >> (0 if offset & 1 else 8)) & 255
            if row != (g, offset, byte):
                raise ValueError(f"wrong input byte at {g}/{offset}")
    if next(loads, None) is not None:
        raise ValueError("extra input reads")

    requests = iter(pads)
    request = next(requests, None)
    prev_field = prev_count = None
    sampled = set()
    edges = []
    held = 0xfff8
    for field, count, _, _, _, _, _, _ in fields:
        if field < 0 or not 0 <= count <= 65535:
            raise ValueError("invalid field snapshot")
        if prev_field is None:
            if count >= first:
                raise ValueError("missing pre-selection boundary")
        elif field != prev_field + 1 or count < prev_count:
            raise ValueError("broken field sequence")
        if count > last and published[last][0] >= field:
            raise ValueError("selection ended before final publication")
        if count <= last and request is not None and request[0] < field:
            raise ValueError(f"wrong bot sample before field {field}")
        if first <= count <= last:
            # At a field boundary the counter can still name the last
            # published IRQ, or it can have advanced to the next one.
            if count < last and published[count + 1][0] < field:
                raise ValueError("counter behind publications")
            if count > first and published[count - 1][0] >= field:
                raise ValueError("counter ahead of publications")
            if prev_count != count:
                if request is None or request[:2] != (field, count):
                    raise ValueError(f"wrong bot sample at field {field}")
                sampled.add(count)
                word = request[2]
                if not 0 <= word <= 0xffff or word & 7:
                    raise ValueError("invalid digital pad")
                if held != word:
                    edges.append((len(sampled), field, count, word))
                    held = word
                request = next(requests, None)
        prev_field, prev_count = field, count
    if prev_count is None or prev_count <= last or first not in sampled:
        raise ValueError("incomplete selection")
    if request is not None and request[1] <= last:
        raise ValueError("extra bot sample")
    if not edges or held != 0xfff8:
        raise ValueError("no closed selection pulse")

    delivered = []
    raw = 0xffffffff
    for g in counts:
        store = calls[g]["store"]
        if store is None or store[2] != published[g][1] or store[0] > published[g][0]:
            raise ValueError(f"unmatched queue store at {g}")
        if raw != store[2]:
            raw = store[2]
            if g == first or len(delivered) == len(edges):
                raise ValueError("unexpected delivery edge")
            edge = edges[len(delivered)]
            if raw != (edge[3] | 0xffff0007) or store[0] < edge[1]:
                raise ValueError(f"wrong delivery edge at {g}")
            delivered.append(Edge(*edge, store[0], g))
    if len(delivered) != len(edges):
        raise ValueError("missing delivery edge")
    return sorted(set(counts) - sampled), delivered
