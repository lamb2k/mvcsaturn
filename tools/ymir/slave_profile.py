"""Read Ymir slave FRT histograms. One little-endian (field, PC, ticks)
record per occupied bin. The field starts at the named timed.tsv row.
Samples estimate time near a PC, including stalls, not instruction costs.
"""
from bisect import bisect_right
from collections import Counter
import struct


def intervals(data, low=3700, high=3760):
    """Validate contiguous complete NTSC fields with slave FRT at /128."""
    if not data or len(data) % 12:
        raise ValueError("empty or truncated profile")
    result = {}
    last = None
    for field, pc, ticks in struct.iter_unpack("<III", data):
        if field != last:
            if last is not None and field != last + 1:
                raise ValueError("nonconsecutive fields")
            result[field] = {}
            last = field
        if pc & 1 or not ticks or pc in result[field]:
            raise ValueError("invalid PC bin")
        result[field][pc] = ticks
    for field, bins in result.items():
        total = sum(bins.values())
        if not low <= total <= high:
            raise ValueError(f"field {field} has {total} ticks")
    return result


def histogram(profile, fields):
    counts = Counter()
    previous = -1
    for field in fields:
        if field <= previous or field not in profile:
            raise ValueError("missing or unordered sample")
        counts.update(profile[field])
        previous = field
    if not counts:
        raise ValueError("no selected fields")
    return counts


def by_symbol(counts, symbols):
    """Nearest preceding text symbol, bounded by the next nm entry.

    Do not carry a name across 1 MiB Saturn memory regions.
    Names indicate regions only. Local labels, inlining and data in text
    require verification in the linked disassembly before attribution.
    """
    names = {}
    for line in symbols:
        parts = line.split()
        if len(parts) != 3:
            continue
        address, kind, name = parts
        if kind not in ("T", "t", "D", "d", "B", "b", "R", "r"):
            continue
        key = int(address, 16)
        if kind in ("t", "T"):
            names[key] = name
        else:
            names.setdefault(key, None)
    starts = sorted(names)
    totals = Counter()
    for pc, ticks in counts.items():
        idx = bisect_right(starts, pc) - 1
        name = names[starts[idx]] if (0 <= idx < len(starts)-1 and
                                        starts[idx] >> 20 == pc >> 20) else None
        totals[name or "unknown"] += ticks
    return totals

