"""Offline ROMG experiments within an entity's existing sectors."""
import struct


def fill_gaps(units, owners, loaded, allow, linked_mask):
    """Return uncovered 64-byte keys per 1 KiB unit and competing owners.

    Use the exact link's sat_romg mask and all ROMG pack memberships.
    Loaded means fully indexed since reset. Excludes demand slot contents.
    This bounds static coverage, not the keys actually accessed in a fill.
    """
    if len(allow) != 524288 or len(linked_mask) != 8192:
        raise ValueError("invalid core map size")
    mask = bytearray(8192)
    for key in range(65536):
        mask[key >> 3] |= (allow[8*key] & 1) << (key & 7)
    if mask != linked_mask:
        raise ValueError("core map differs from link")
    indexed = set(loaded)
    known = set()
    for key, packs in owners.items():
        if (type(key) is not int or not 0 <= key < 65536 or not packs
                or any(type(e) is not int or not 0 <= e < 64 for e in packs)):
            raise ValueError("invalid pack membership")
        known.update(packs)
    if any(type(e) is not int or e not in known for e in indexed):
        raise ValueError("unknown indexed pack")
    gaps = {}
    for unit in units:
        if type(unit) is not int or not 0 <= unit < 4096:
            raise ValueError("invalid fill unit")
        gaps[unit] = {
            k: tuple(sorted(owners.get(k, ())))
            for k in range(16*unit, 16*unit+16)
            if not (allow[k*8] & 1) and indexed.isdisjoint(owners.get(k, ()))
        }
    return gaps


def _inputs(padded, size, additions, program, allow, other_keys):
    if len(program) != 4194304 or len(allow) != 524288:
        raise ValueError("bad program or core map")
    if not 8 <= size <= len(padded) or len(padded) != (size+2047)//2048*2048:
        raise ValueError("bad sector extent")
    count, reserved, head = struct.unpack_from(">HHI", padded)
    if (not count or reserved or head != (8+2*count+63)//64*64
            or size != head+64*count or any(padded[size:])
            or any(padded[8+2*count:head])):
        raise ValueError("invalid header or occupied padding")
    keys = struct.unpack_from(f">{count}H", padded, 8)
    if len(set(keys)) != count or tuple(sorted(keys)) != keys:
        raise ValueError("unordered or duplicate base key")
    for i, key in enumerate(keys):
        start = head+64*i
        if padded[start:start+64] != program[64*key:64*key+64]:
            raise ValueError("base payload mismatch")
    extra = tuple(additions)
    blocked = set(keys).union(other_keys)
    if not extra or any(type(k) is not int or not 0 <= k < 65536
                        or k in blocked or allow[8*k] & 1 for k in extra):
        raise ValueError("invalid or already owned addition")
    if len(set(extra)) != len(extra):
        raise ValueError("duplicate addition")
    return count, head, keys, extra


def stage_trailer(padded, size, additions, program, allow, *, resident):
    """Place an independent blob in padding. Keep the directory unchanged.

    For one diagnostic lineup only. Include all live mappings in resident,
    including demand fills. A full-sector read must deliver the tail into
    free space. Recheck ownership at publication and discard on arena reset.
    """
    _, _, _, extra = _inputs(padded, size, additions, program, allow, resident)
    n = len(extra)
    if n > 28 or size + 64*(n+1) > len(padded):
        raise ValueError("trailer exceeds one header or sector padding")
    keys = sorted(extra)
    out = bytearray(padded)
    struct.pack_into(f">HHI{n}H", out, size, n, 0, 64, *keys)
    for i, key in enumerate(keys, 1):
        pos = size + 64*i
        out[pos:pos+64] = program[key*64:key*64+64]
    return bytes(out)


def trailer_room(sizes, loaded, stage, top, extent, count, tables, pages):
    """Screen a final stage load with 24 fill slots and no live tail tables.

    Reject if any later entity could fit before admission. This conservative
    rule also covers stage changes without a fighter reset. Reserve room for
    24 tail tables, a 512-byte margin and 64 new primary demand tables.
    """
    if (any(type(v) is not int for v in (stage, top, extent, count, tables, pages)) or
            not 48 <= stage < 58 or len(sizes) != 64 or len(loaded) != 6 or
            any(type(e) is not int for e in loaded) or
            loaded[0] != 63 or any(not 0 <= e < 48 for e in loaded[1:5]) or
            loaded[-1] != stage or len(set(loaded)) != len(loaded) or
            any(type(n) is not int or n < 0 or n % 64 for n in sizes) or
            any(not 0 <= e < 64 or not sizes[e] for e in loaded) or
            top != sum(sizes[e] for e in loaded)):
        raise ValueError("inconsistent load history")
    if (extent != (sizes[stage]+2047)//2048*2048 or not 1 <= count <= 28 or
            sizes[stage]+64*(count+1) > extent):
        raise ValueError("incomplete sector delivery")
    remaining = 278528 - top
    if (remaining < 24*128+512+max(extent-sizes[stage], 2048+64*(count+1))
            or not 0 <= pages <= count or not 0 <= tables <= 320-64-pages):
        raise ValueError("insufficient arena or tables")
    if any(0 < n <= remaining for e, n in enumerate(sizes) if e not in loaded):
        raise ValueError("a future pack could fit")
    return top + 64*(count+1)


def extend(padded, size, additions, program, allow, *, other_keys, grow_header=False):
    """Return the new unpadded blob. Update its directory size separately.

    Keep the original header size unless grow_header permits relocating
    the data within this extent. Preserve the 384-key indexing pass count.
    Exclude other entities' keys so the last writer cannot change ownership.
    Arena and table admission still need verification for each match.
    """
    count, head, keys, extra = _inputs(padded, size, additions, program, allow, other_keys)
    merged = sorted(keys+extra)
    n = len(merged)
    if grow_header:
        head = (8+2*n+63)//64*64
    if 8+2*n > head or head+64*n > len(padded) or (n-1)//384 != (count-1)//384:
        raise ValueError("header, sector or indexing budget exceeded")
    out = bytearray(head+64*n)
    struct.pack_into(f">HHI{n}H", out, 0, n, 0, head, *merged)
    for i, key in enumerate(merged):
        start = head+64*i
        out[start:start+64] = program[64*key:64*key+64]
    return bytes(out)


def admission_losses(sizes, growth, orders, arena):
    """Yield each order and its first lost entity under gl_want byte admission.

    Supply the actual first-use order, including common and provisional packs.
    A skipped pack is marked done too. This only models the arena until reset.
    Table exhaustion, data overlap, dynamic tail allocations and timing need
    separate checks. Pass the effective arena after any fixed reservations.
    """
    if type(arena) is not int or arena < 0 or not growth.keys() <= sizes.keys():
        raise ValueError("invalid arena or unknown extended pack")
    if any(type(n) is not int or n < 0 or n % 64 for n in sizes.values()):
        raise ValueError("expected aligned base packs")
    if any(type(n) is not int or n <= 0 or n % 64 or not sizes[e]
           for e, n in growth.items()):
        raise ValueError("expected aligned additions to existing packs")
    for order in orders:
        sequence = tuple(dict.fromkeys(order))
        before = after = arena
        for e in sequence:
            n = sizes[e]
            trial = n + growth.get(e, 0)
            if n <= before:
                before -= n
                if trial > after:
                    yield sequence, e, trial - after
                    break
            if trial <= after:
                after -= trial
