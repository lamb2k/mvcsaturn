"""Check the two-way table cache on a fixed-slot Practice link.

The emulator reports the lookup just before adding the guest address.
A nonzero delta can resemble a live code pointer even for a stale way.
The image supplies an independent range directory for each owner.
"""
from bisect import bisect_right
from struct import unpack_from


def table_ranges(blob):
    """Read the big-endian OPX directory, including its payload bounds."""
    if len(blob) < 4:
        raise ValueError("short table")
    count, = unpack_from(">I", blob)
    data = 4 + count * 12
    if data > len(blob):
        raise ValueError("short directory")
    result = {}
    last = 0
    for i in range(count):
        start, size, pos = unpack_from(">III", blob, 4 + i * 12)
        if (not size or start < last or start + size > 1 << 32 or pos < data
                or pos + size > len(blob) or (pos ^ start) & 1):
            raise ValueError("invalid table range")
        result[start] = size, pos
        last = start + size
        data = pos + size
    return result


def validated_way(words, residents, bases, tables):
    """Return owner, physical range start and live flag for one short entry.

    tables[None] is the main list, other keys are linked group numbers.
    Each value is a pair of table offset in the owner and parsed directory.
    Refuse truncated long ranges on this link rather than guessing a start.
    """
    if (len(words) != 3 or len(bases) != len(residents) or
            any(type(v) is not int or not 0 <= v <= 0xffffffff for v in words)):
        raise ValueError("invalid cache record")
    lo, delta, word = words
    length, tag = word >> 16, word & 65535
    if not length:
        if any(words):
            raise ValueError("invalid empty way")
        return None
    if tag == 0x8000:
        group, base, live = None, 0x200000, True
    else:
        slot, group = tag >> 8, tag & 255
        if slot >= len(bases) or group not in tables:
            raise ValueError("unknown cache owner")
        base, live = bases[slot], residents[slot] == group
    offset, ranges = tables[group]
    if lo not in ranges:
        raise ValueError("unknown cache range")
    size, pos = ranges[lo]
    addr = base + offset + pos
    if size != length or (delta + lo) & 0xffffffff != addr:
        raise ValueError("cache range disagrees with linked image")
    return group, addr, live


def cache_hit(row, bases, tables):
    """Validate a recorded fast hit against both ways, in search order."""
    widths = {0x60141e4: 1, 0x6014284: 2, 0x6014324: 4}
    if (len(row) != 28 or len(bases) != 12 or
            any(type(v) is not int or not 0 <= v <= 0xffffffff for v in row)):
        raise ValueError("invalid hit sample")
    field, pc, op, delay, _, version, observed, address, delta, ptr = row[:10]
    cache_set = address >> 8 & 63
    if (not field or pc not in widths or op != 0x334c or delay or version != observed
            or ptr != 0x60e7bb0 + 24 * cache_set):
        raise ValueError("bad lookup site, version or set")
    for way in (0, 1):
        entry = row[10+3*way:13+3*way]
        lo, saved, word = entry
        if not 0 <= address - lo < word >> 16:
            continue
        group, start, live = validated_way(entry, row[16:], bases, tables)
        if not live:
            continue
        if saved != delta or address + widths[pc] > lo + (word >> 16):
            raise ValueError("wrong way or read across range end")
        return way, group, start + address - lo
    raise ValueError("no valid way for hit")


def call_targets(dispatches, targets, bases, code_sizes):
    """Pair each dispatch with the actual SH-2 indirect call in order."""
    calls = (d for d in dispatches if d[1] == 0x60167e4)
    total = 0
    for d, target in zip(calls, targets, strict=True):
        field, opcode, delay, serial, addr, _ = target
        group, slot = d[11:13]
        offset = d[9]
        if (not 0 <= slot < len(bases) or not 0 <= group < len(code_sizes)
                or d[19] != group or not 0 <= offset < code_sizes[group] or offset & 1
                or serial != d[4] + 1 or field < d[0] or opcode != 0x4f22
                or delay or addr != bases[slot] + offset):
            raise ValueError("unexpected dispatch target")
        total += 1
    if not total:
        raise ValueError("missing call history")
    return total


class TableReads:
    """Compare actual SH-2 table loads with independent linked bytes.

    Supply each owner's table offset and blob. Main uses None and offset
    zero. ROM fallback needs its own evidence and is reported separately.
    """
    sites = {
        0x60141e6: ("fast", 1, 0x6030), 0x6014286: ("fast", 2, 0x6031),
        0x6014326: ("fast", 4, 0x6131), 0x6017ce4: ("slow", 1, 0x6000),
        0x6017d24: ("slow", 2, 0x6001), 0x6017d64: ("slow", 4, 0x6101),
        0x6017cfc: ("rom", 1, 0x6000), 0x6017d3c: ("rom", 2, 0x6001),
        0x6017d82: ("rom", 4, 0x6201),
    }

    def __init__(self, bases, blobs):
        if len(bases) != 12 or None not in blobs or blobs[None][0]:
            raise ValueError("expected fixed slots and main table")
        self.bases = tuple(bases)
        self.blobs = blobs
        self.ranges = {g: table_ranges(b) for g, (_, b) in blobs.items()}
        self.starts = {g: tuple(r) for g, r in self.ranges.items()}

    def shared_bytes(self):
        """Reject inconsistent bytes even when two owners split ranges differently."""
        data = {}
        shared = set()
        for group, directory in self.ranges.items():
            _, blob = self.blobs[group]
            for start, (size, pos) in directory.items():
                for address, byte in enumerate(blob[pos:pos+size], start):
                    if address in data:
                        if data[address] != byte:
                            raise ValueError("conflicting owner bytes")
                        shared.add(address)
                    else:
                        data[address] = byte
        return shared

    def lookup(self, group, address, width):
        """Return owner-relative offset and big-endian value or None."""
        if width not in (1, 2, 4) or not 0 <= address <= 0xffffffff:
            raise ValueError("invalid table access")
        keys = self.starts.get(group, ())
        i = bisect_right(keys, address)-1
        if i < 0:
            return None
        lo = keys[i]
        size, pos = self.ranges[group][lo]
        if address >= lo+size:
            return None
        if address+width > lo+size:
            raise ValueError("read crosses linked range")
        pos += address-lo
        off, blob = self.blobs[group]
        return off+pos, int.from_bytes(blob[pos:pos+width], "big")

    def verify(self, row):
        """Fast hits may use a different valid owner of shared bytes."""
        if len(row) not in (8, 20) or any(type(v) is not int or not 0 <= v <= 0xffffffff
                                          for v in row):
            raise ValueError("invalid load record")
        field, pc, op, delay, _, address, ptr, value = row[:8]
        if pc not in self.sites or not field or delay:
            raise ValueError("unrecognized load")
        kind, width, expected = self.sites[pc]
        if (op != expected or (len(row) == 8) != (kind == "fast" and ptr < self.bases[0])
                or value >= 1 << (8*width) or not ptr):
            raise ValueError("wrong load opcode, width or residents")
        live = [g for g in row[8:] if g != 65535]
        if len(live) != len(set(live)):
            raise ValueError("duplicate resident")
        owners = [(None, 0x200000)]
        for i, g in enumerate(row[8:]):
            if g == 65535:
                continue
            if g >= 240:
                raise ValueError("invalid group number")
            owners.append((g, self.bases[i]))
        for group, base in owners:
            found = self.lookup(group, address, width)
            if found is None:
                continue
            if kind == "fast" and ptr != base + found[0]:
                continue
            if kind == "rom" or (ptr, value) != (base + found[0], found[1]):
                raise ValueError("wrong owner, pointer or table bytes")
            return kind, width, group
        if kind != "rom":
            raise ValueError("no matching owner")
        return kind, width, None
