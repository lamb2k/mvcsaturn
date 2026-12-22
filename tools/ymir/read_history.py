"""Cold sector histories from ordered completed loader reads, including async.

Input stamps must share one timebase. Select the closed transactions upstream.
This counts observed references, without assuming a physical cache or speedup.
"""
from collections import OrderedDict
from dataclasses import dataclass


@dataclass(frozen=True)
class Transfer:
    name: str
    sector: int
    sectors: int
    begin: int
    end: int


def whole_request(parts):
    """Collapse one independently matched transaction for recency only.

    Pass consecutive calls in issue order. The caller verifies request
    identity and file boundaries. Time individual calls separately because
    the envelope includes any gap between calls.
    """
    parts = tuple(parts)
    if not parts:
        raise ValueError("empty request")
    first = parts[0]
    cursor = first.sector
    end = 0
    for part in parts:
        if (part.name != first.name or part.sector != cursor
                or not end <= part.begin <= part.end or part.sectors <= 0):
            raise ValueError("nonconsecutive request")
        cursor += part.sectors
        end = part.end
    return Transfer(first.name, first.sector, cursor-first.sector, first.begin, end)


def whole_overlay_reads(transfers, capacities, *, start, stop, files=None):
    """Count fully covered overlay reads before touching their sectors.

    Cold at start. Include carry-in on completion in [start, stop). Equal
    timestamps retain caller order. Exclude other files only after checking
    ordering, so concurrent reads cannot silently change the interpretation.
    Capacities are numbers of distinct file-relative 2048-byte sectors.
    """
    capacities = tuple(capacities)
    if (not capacities or any(type(n) is not int or n <= 0 for n in capacities)
            or len(set(capacities)) != len(capacities)
            or type(start) is not int or type(stop) is not int or not 0 <= start < stop):
        raise ValueError("invalid history window or capacities")
    hits = dict.fromkeys(capacities, 0)
    if files is not None:
        files = _names(files)
        if "OVL.BIN" not in files:
            raise ValueError("history must include overlays")
    total = carry = 0
    for r, depth in read_depths(transfers, max(capacities), start=start, stop=stop, files=files):
        carry += r.begin < start
        if r.name == "OVL.BIN":
            total += 1
            if depth is not None:
                for n in hits:
                    hits[n] += depth <= n
    return dict(overlays=total, covered=hits, carry_in=carry)


def _names(files):
    if isinstance(files, str):
        raise ValueError("expected a collection of filenames")
    return frozenset(files)


def read_depths(transfers, limit, *, start, stop, files=None):
    """Yield each included read and the minimum history covering its full extent.

    None means at least one sector was absent from the bounded history.
    Consume the entire generator before accepting the stream as ordered.
    """
    if (type(limit) is not int or limit <= 0 or type(start) is not int
            or type(stop) is not int or not 0 <= start < stop):
        raise ValueError("invalid depth limit or window")
    if files is not None:
        files = _names(files)
    history = OrderedDict()
    previous = 0
    for r in transfers:
        if (not isinstance(r.name, str) or not r.name or r.name == "-"
                or any(type(i) is not int for i in (r.sector, r.sectors, r.begin, r.end))
                or r.sector < 0 or r.sectors <= 0 or not previous <= r.begin <= r.end):
            raise ValueError("bad extent, overlap or out-of-order read")
        previous = r.end
        if not start <= r.end < stop or (files is not None and r.name not in files):
            continue
        if r.sectors > limit:
            # A larger read cannot be fully present. Only its tail survives.
            yield r, None
            history.clear()
            for i in range(r.sector+r.sectors-limit, r.sector+r.sectors):
                history[r.name, i] = None
            continue
        needed = {(r.name, i) for i in range(r.sector, r.sector+r.sectors)}
        depth = None
        if needed <= history.keys():
            for depth, key in enumerate(reversed(history), 1):
                needed.discard(key)
                if not needed:
                    break
        yield r, depth
        for i in range(r.sector, r.sector+r.sectors):
            key = (r.name, i)
            history[key] = None
            history.move_to_end(key)
            if len(history) > limit:
                history.popitem(last=False)
