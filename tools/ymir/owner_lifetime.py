"""Identify sampled releases and later claims in an authenticated owner stream."""
import struct

from owner_window import owner_window


def occupancy(samples, pages, pointer, start, stop):
    """Return half-open spans with identical free-page bitmasks.

    An owner ID change alone does not release a page. Call separately for
    disjoint observations. The first sample cannot establish prior use.
    """
    pages = tuple(pages)
    summary = owner_window([samples], pages, pointer, start, stop)
    record = struct.Struct(f">III{len(pages)}s")
    spans = []
    previous = free = None
    bits = tuple(1 << p for p in pages)
    released, reclaimed = {}, {}
    for field, _, _, owners in record.iter_unpack(samples):
        if owners == previous:
            continue
        previous = owners
        current = sum(bit for bit, owner in zip(bits, owners) if not owner)
        if current == free:
            continue
        if free is not None:
            spans.append((begin, field, free))
            for p in _indices(current & ~free):
                released[p] = field
            for p in _indices(free & ~current):
                if p in released:
                    reclaimed.setdefault(p, (released[p], field))
        begin, free = field, current
    spans.append((begin, stop, free))
    return dict(spans=spans, distinct=len({s[2] for s in spans}),
                first_reclaim=reclaimed, boundaries=summary)


def _indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def stable_window(spans, first, stop):
    """Intersect free pages over [first, stop). Require complete coverage."""
    if first >= stop:
        raise ValueError("empty range")
    cursor, common = first, None
    for lo, hi, free in spans:
        if hi <= first or lo >= stop:
            continue
        if max(first, lo) != cursor or hi <= lo or not 0 <= free < 1 << 1024:
            raise ValueError("gap or overlap in sampled window")
        common = free if common is None else common & free
        cursor = min(stop, hi)
    if cursor != stop:
        raise ValueError("missing sampled endpoints")
    return frozenset(_indices(common))
