"""Resolve sampled MvC loader descriptors to file sectors, not drive commands."""
import struct
from itertools import groupby

SECTOR = 2048


def sector_footprint(spans):
    """Count sampled references by file. Recompute repeats after filtering.

    Pass ordered runs from chain, one entry per descriptor run. Distinct
    sectors are a union over time, not a simultaneous residency estimate.
    """
    by_file = {}
    previous_end = None
    for span in spans:
        name = span.get("file")
        if not isinstance(name, str) or not name:
            raise ValueError("missing file")
        start, fields, sector, count, offset, size = (
            span.get(k) for k in ("field", "fields", "sector", "sectors", "offset", "size"))
        if (any(type(x) is not int for x in (start, fields, sector, count, offset, size))
                or min(start, sector, offset) < 0 or min(fields, count, size) < 1
                or offset >= SECTOR or count != (offset + size + SECTOR - 1) // SECTOR
                or count > 4096 or (previous_end is not None and start < previous_end)):
            raise ValueError("invalid or overlapping sector span")
        previous_end = start + fields
        stats = by_file.setdefault(name, dict(runs=0, fields=0, payload=0, references=0,
                                               unique=0, repeated=0, seen=set()))
        stats["runs"] += 1
        stats["fields"] += fields
        stats["payload"] += size
        stats["references"] += count
        stats["seen"].update(range(sector, sector + count))
    for stats in by_file.values():
        stats["unique"] = len(stats.pop("seen"))
        stats["repeated"] = stats["references"] - stats["unique"]
    return by_file


def resolve(group, cap, overlay):
    """Return filename, first sector, byte offset, payload size, sectors read."""
    if not 0 <= group <= 65535 or not 0 < cap < 2**32:
        raise ValueError("invalid group or capacity")
    if group & 0x4000:
        return "ROMG.BIN", group & 0x3fff, 0, cap, (cap+2047)//2048
    if group & 0x2000:
        off, size = divmod(cap, 65536)
        if not size or (off+size > SECTOR and (off or size != 4096)):
            raise ValueError("invalid fill")
        return "ROMD.BIN", group & 0x1fff, off, size, (size+2047)//2048
    if group & 0x8000:
        piece = group & 0x7ff
        if piece >= 1280:
            raise ValueError("invalid piece")
        return "ROMD.BIN", piece*3, 0, 4160, 3
    if len(overlay) < 4096 or overlay[:4] != b"OVLE":
        raise ValueError("invalid overlay directory")
    count, = struct.unpack_from(">I", overlay, 4)
    if not group < count <= 510:
        raise ValueError("unknown overlay")
    sector, size = struct.unpack_from(">II", overlay, 8+8*group)
    if sector < 2 or not 16 <= size <= cap:
        raise ValueError("invalid overlay range")
    return "OVL.BIN", sector, 0, size, (size+2047)//2048


def verify_overlay(overlay, group, cap, base, link, raw, ready, opx):
    """Check a full-sector transfer and the image at the slave's acknowledgement.

    Supply uncached slot snapshots before relocation and after publication of
    the range-list address. Extra bytes beyond the transfer belong to the slot.
    """
    name, sector, _, size, count = resolve(group, cap, overlay)
    span = count * SECTOR
    if (name != "OVL.BIN" or min(base, link) <= 0 or (base | link) & 3 or
            max(base, link) + span > 2**32 or min(len(raw), len(ready)) < span):
        raise ValueError("invalid overlay transfer")
    start = sector * SECTOR
    expected = bytearray(overlay[start:start + span])
    if len(expected) != span or raw[:span] != expected:
        raise ValueError("wrong raw overlay")
    code, relocations, offset = struct.unpack_from(">HHI", expected, size - 8)
    end = (code + 2 * relocations + 3) & ~3
    if end > size - 8 or (offset and (offset != end or offset >= size - 8)):
        raise ValueError("bad overlay footer")
    if opx != (base + offset if offset else 0):
        raise ValueError("wrong range-list address")
    positions = {struct.unpack_from(">H", expected, code + 2*i)[0]
                 for i in range(relocations)}
    if len(positions) != relocations:
        raise ValueError("duplicate relocation")
    for pos in positions:
        if pos & 1 or pos + 4 > code or pos + 2 in positions:
            raise ValueError("bad relocation position")
        word, = struct.unpack_from(">I", expected, pos)
        struct.pack_into(">I", expected, pos, (word + base - link) & 0xffffffff)
    if ready[:span] != expected:
        raise ValueError("wrong relocated overlay")
    return relocations


def chain(rows, overlay, lengths, start, end):
    """Include earlier rows as history. Report repeats within [start,end) separately."""
    if not rows or not rows[0]["field"] <= start < end <= rows[-1]["field"]+1:
        raise ValueError("outside trace")
    if any(b["field"] != a["field"]+1 for a,b in zip(rows, rows[1:])):
        raise ValueError("missing field")
    def key(r):
        if r["req"] == 1:
            return r["rom"], r["cap"], r["dst"]
    history, window = set(), set()
    slices = {}
    result = []
    for descriptor, samples in groupby(rows, key):
        if descriptor is None:
            continue
        span = list(samples)
        lo, hi = span[0]["field"], span[-1]["field"]+1
        if lo >= end:
            break
        group, cap, dst = descriptor
        name, first, offset, size, n = resolve(group, cap, overlay)
        if (first+n)*SECTOR > lengths[name]:
            raise ValueError("sector beyond file")
        keys = {(name, first+i) for i in range(n)}
        if hi <= start:
            history.update(keys)
            continue
        key = name, first, offset, size
        previous = slices.get(key)
        slices[key] = lo
        result.append(dict(previous_slice_field=previous, field=lo, fields=min(end,hi)-max(start,lo), group=group,
                           destination=dst, file=name, sector=first, offset=offset, size=size,
                           sectors=n, prior=len(history & keys), repeated=len(window & keys)))
        window.update(keys)
    return result
