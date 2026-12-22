"""Host-only pattern reordering for a sparse Scroll 3 pool before disc compression."""
import struct


def swap_runs(table, characters, left, right, count):
    """Swap equal runs of 16x16 patterns, keeping the blank and both flip bits.

    Indices are relative to the Scroll 3 character pool. The caller checks the
    resulting packed sector count, VRAM layout and cycle recipe independently.
    """
    if not characters or len(characters) % 128 or not table or len(table) % 10:
        raise ValueError("malformed pool or sparse table")
    size = len(characters) // 128
    low, high = sorted((left, right))
    if size > 16384 or low < 1 or count < 1 or low + count > high or high + count > size:
        raise ValueError("invalid, overlapping or blank pattern range")
    out = bytearray(characters)
    a, b, n = low*128, high*128, count*128
    out[a:a+n], out[b:b+n] = out[b:b+n], out[a:a+n]
    mapped = bytearray(table)
    previous = -1
    for pos in range(0, len(table), 10):
        code, *entries = struct.unpack_from(">5H", table, pos)
        if code <= previous:
            raise ValueError("unsorted or duplicate sparse key")
        previous = code
        for j, value in enumerate(entries):
            if value == 0xffff:
                continue
            idx = value & 0x3fff
            if idx >= size:
                raise ValueError("pattern outside pool")
            if low <= idx < low + count:
                idx += high - low
            elif high <= idx < high + count:
                idx -= high - low
            target = (value & 0xc000) | idx
            if target == 0xffff:
                raise ValueError("remap would produce a missing quadrant")
            struct.pack_into(">H", mapped, pos + 2 + j*2, target)
    return bytes(mapped), bytes(out)
