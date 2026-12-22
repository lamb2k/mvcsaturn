"""Host-only active-start preload screen. Never writes program data or changes a disc."""
import struct
from fill_replay import BASE, replay


def boundary_table(program, romd, offsets, budget):
    """Return sorted big-endian slot keys and aligned 4-byte ROM values.

    Each key indexes a 64-byte granule. Its value begins at byte 62.
    A 4096-byte ROM page occupies three sectors on this disc layout.
    """
    if len(program) != 0x400000 or len(romd) < 1024 * 6144:
        raise ValueError("invalid program or ROMD size")
    offsets = sorted(set(offsets))
    if not offsets or 6 * len(offsets) > budget:
        raise ValueError("boundary table outside budget")
    values = bytearray()
    for a in offsets:
        if not 0 <= a < len(program) or a % 64 != 62 or a % 4096 == 4094:
            raise ValueError("invalid boundary word")
        pos = (a // 4096) * 6144 + a % 4096
        if romd[pos:pos+4] != program[a:a+4]:
            raise ValueError("ROMD data mismatch")
        values.extend(program[a:a+4])
    return struct.pack(f">{len(offsets)}H", *(a // 64 for a in offsets)), bytes(values)


def screen(initial, events, keys, allow):
    """Validate the original trace, then replay fixed requests with free entries populated.

    Ring entries remain owned even when a later eviction is likely. Reserve a full
    sector-rounded load, 24 tail pairs, 512 spare bytes and 64 spare tables.
    Captures omit empty allocated page IDs, so count those pages again for safety.
    """
    edges = []
    _, before = replay(initial, events, piece_edges=edges)
    state = list(struct.unpack("<65594I", initial))
    top, tables = state[2], state[4]
    keys = tuple(keys)
    if not keys or keys != tuple(sorted(set(keys))) or keys[0] < 0 or keys[-1] >= 65536:
        raise ValueError("expected ascending unique granule keys")
    if len(allow) != 524288 or top % 64:
        raise ValueError("invalid core map or arena alignment")
    for k in keys:
        if allow[8*k] & 1 or state[58+k]:
            raise ValueError(f"occupied granule {k}")
    offset = (8 + 2*len(keys) + 63) // 64 * 64
    size = offset + 64*len(keys)
    sectors = (size + 2047) // 2048
    free = BASE*64 - top - 2048*sectors - 24*128 - 512
    pages = {58 + (k & ~63) for k in keys}
    extra = sum(not any(state[p:p+64]) for p in pages)
    if free < 0 or tables + extra + 64 > 320:
        raise ValueError("insufficient arena or tables")
    state[2] += size
    state[4] += extra
    for i, k in enumerate(keys):
        state[58+k] = (top+offset)//64 + i + 1
    trial = []
    _, after = replay(struct.pack("<65594I", *state), events, validate=False, piece_edges=trial)
    if edges != trial:
        raise ValueError("piece fallback changed")
    return dict(payload=size, sectors=sectors, spare_bytes=free, extra_tables=extra,
                original_fills=len(before), modeled_fills=len(after))
