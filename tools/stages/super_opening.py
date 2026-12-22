"""Reproduce the private ST03, ST00 or ST02 opening trial. Set STG_WORK as for convert.

Only the initial scroll 3 effect image is covered. No default build uses this.
The control carries identical art and layout with the new lookup entries masked.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zlib

import convert

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gfx"))
import pack_cd

SOURCE = "04fcf046fa7bf7b9cabbbf40596fa093a8f284875dd0d62dfab62e1dc98334d1"
RESULT = "6a43b28277bcf5d5a456b0b94ffde0bf8e51a19eda9d48e9cf6399806b1120a7"
ST02_SOURCE = "a00cac19b4e48d0804608b1b5cc38e7a778a5668b9ca750722b56d788aec422d"


def unpack(data):
    head, = struct.unpack_from(">I", data, 48)
    magic, count, chunk, size = struct.unpack_from(">4sIII", data, head)
    if magic != b"ZCHK" or chunk != 16384 or not 0 < count <= 48:
        raise ValueError("invalid stage chunks")
    out = bytearray(data[:head])
    out[31] &= ~4
    pos = head + 2048
    for sectors in struct.unpack_from(f">{count}H", data, head + 16):
        end = pos + sectors * 2048
        out.extend(zlib.decompress(data[pos:end], -15))
        pos = end
    if len(out) != head + size or pos + 2048 != len(data):
        raise ValueError("stage length mismatch")
    return out


def _update_cycles(out):
    # NBG2 now also reads character data in B1 at T7.
    chars = [[struct.unpack_from(">II", out, 88 + 88 * layer + 8 * part)
              for part in range(4)] for layer in range(3)]
    cycles = convert.cycle_words({"chars": chars})
    for pos in range(296, 392, 4):
        reg, = struct.unpack_from(">H", out, pos)
        if 16 <= reg < 32:
            struct.pack_into(">H", out, pos + 2, cycles[(reg - 16) // 2])


def extend(data, gfx, *, masked=False):
    if hashlib.sha256(data).hexdigest() != SOURCE:
        raise ValueError("expected MVC299 ST03.BIN")
    old = unpack(data)
    ct, size, offset, length, low, high, count = struct.unpack_from(">7I", old, 216)
    pool = convert.LayerPool(2, gfx)
    for code in range(0x14c2, 0x1520):
        pool.add_code(code)
    # Reuse the stage blank at index zero and preserve all previous indices.
    cells = pool.char_blob()[128:]
    extra = bytearray()
    for code, entries in sorted(pool.table.items()):
        extra.extend(struct.pack(">H", code))
        for idx, flip in entries:
            slot = length // 128 + idx - 1 if idx else 0
            extra.extend(struct.pack(">H", (flip << 14) | slot))
    end = ct + size
    start, used = struct.unpack_from(">II", old, 88)
    base = (start + used + 127) & ~127
    head, = struct.unpack_from(">I", old, 48)
    if (end + len(extra) > head or base + len(cells) > 0x7fe00
            or offset + length != len(old) or high >= min(pool.table)):
        raise ValueError("opening exceeds reserved space")
    out = old + cells
    out[end:end + len(extra)] = extra
    struct.pack_into(">H", out, 214, (length + len(cells)) // 128)
    struct.pack_into(">7I", out, 216, ct, size + len(extra), offset,
                     length + len(cells), low, max(pool.table), count + len(pool.table))
    struct.pack_into(">II", out, 272, base, len(cells))
    struct.pack_into(">I", out, 24, int.from_bytes(old[24:28], "big") + len(cells))
    _update_cycles(out)
    packed = pack_cd.zipbody(out)
    if unpack(packed) != out or hashlib.sha256(packed).hexdigest() != RESULT:
        raise ValueError("unexpected opening data or compression")
    if masked:
        packed = bytearray(packed)
        for pos in range(end, end + len(extra), 10):
            packed[pos + 2:pos + 10] = b"\xff" * 8
    return bytes(packed)



def _merge_quads(native, source, cells, old_cells, *, masked=False):
    """Keep the stage's original slots even if its pool order differs."""
    if (not native or not native.keys() < source.keys() or not old_cells
            or len(old_cells) % 128 or len(cells) % 128
            or not len(old_cells) <= len(cells) < 16384 * 128):
        raise ValueError("invalid Scroll 3 pool")
    slots = {bytes(old_cells[i:i+128]): i // 128 for i in range(0, len(old_cells), 128)}
    ids = [slots.get(bytes(cells[i:i+128])) for i in range(0, len(old_cells), 128)]
    if ids[0] != 0 or set(ids) != set(range(len(ids))):
        raise ValueError("native slot mismatch")
    ids.extend(range(len(ids), len(cells) // 128))
    records = bytearray()
    for code, quads in sorted(source.items()):
        if len(quads) != 4 or any(not 0 <= i < len(ids) or not 0 <= f < 4 for i, f in quads):
            raise ValueError("invalid Scroll 3 quadrant")
        row = tuple((flip << 14) | ids[i] for i, flip in quads)
        if code in native:
            if row != native[code]:
                raise ValueError("changed native quadrant")
        elif masked:
            row = (0xffff,) * 4
        records.extend(struct.pack(">5H", code, *row))
    return records


def extend_st02(data, gfx, *, masked=False):
    """MVC812 host experiment. Append the first observed effect image only."""
    if hashlib.sha256(data).hexdigest() != ST02_SOURCE:
        raise ValueError("expected MVC810 ST02.BIN")
    old = unpack(data)
    head, = struct.unpack_from(">I", old, 48)
    ct, size, offset, length, low, high, count = struct.unpack_from(">7I", old, 216)
    native = {row[0]: row[1:] for row in struct.iter_unpack(">5H", old[ct:ct+size])}
    pool = convert.LayerPool(2, gfx)
    for code in sorted(native):
        pool.add_code(code)
    if len(pool.blobs) * 128 != length or len(native) != count:
        raise ValueError("unexpected native geometry")
    for code in range(0x14c2, 0x1520):
        pool.add_code(code)
    cells = pool.char_blob()
    extra = cells[length:]
    records = _merge_quads(native, pool.table, cells, old[offset:], masked=masked)
    # The last sparse table needs one more sector. Shift body file offsets
    # only. All three layers keep their original VRAM addresses.
    shift = 2048
    start, used = struct.unpack_from(">II", old, 176)
    base = start + used
    if (len(records) != size + 940 or len(extra) != 351 * 128
            or not low <= 0x14c2 < 0x1520 <= high or any(old[ct+size:head])
            or ct + len(records) > head + shift or head + shift > pack_cd.HEAD_MAX
            or any(old[288:296]) or base != 0x6fc80 or base + len(extra) > 0x7fe00):
        raise ValueError("opening exceeds ST02 layout")
    out = old[:head] + bytes(shift) + old[head:] + extra
    out[ct:ct+len(records)] = records
    for pos in (48, 136, 224):
        struct.pack_into(">I", out, pos, struct.unpack_from(">I", old, pos)[0] + shift)
    struct.pack_into(">H", out, 214, len(cells) // 128)
    struct.pack_into(">I", out, 220, len(records))
    struct.pack_into(">I", out, 228, len(cells))
    struct.pack_into(">I", out, 240, len(pool.table))
    struct.pack_into(">II", out, 288, base, len(extra))
    struct.pack_into(">I", out, 24, struct.unpack_from(">I", old, 24)[0] + len(extra))
    _update_cycles(out)
    packed = pack_cd.zipbody(out)
    if unpack(packed) != out:
        raise ValueError("ST02 chunk round trip failed")
    return packed


def extend_st00(data, gfx, opening, *, masked=False):
    """Private ST00 opening only. Keep all old slots and layer bounds."""
    from effect_preload import opening_records, preload
    if hashlib.sha256(data).hexdigest() != "5276f0a63bec39cb6b8de8c238eba25acde13b9082f9ad8543c31bff7549728a":
        raise ValueError("expected frozen ST00")
    old = unpack(data)
    native = {k: row for k, *row in struct.iter_unpack(">5H", old[10152:12772])}
    pool = convert.LayerPool(2, gfx)
    for code in sorted(native):
        pool.add_code(code)
    slots = {bytes(old[i:i+128]): (i-253888)//128 for i in range(253888, len(old), 128)}
    ids = {i: slots[convert.saturn_cells(p)] for i, p in enumerate(pool.blobs)}
    if sorted(ids.values()) != list(range(622)):
        raise ValueError("native slot mismatch")
    extra = sorted({v >> 16 for v in opening} - native.keys())
    for code in extra:
        pool.add_code(code)
    _, selected = preload(opening, opening, pool.table, 622, 0, opening_origin=(2, 0))
    ids.update({k: i for i, k in enumerate(selected, 622)})
    effect = {k: [(flip << 14) | 8192 | ids[i] for i, flip in pool.table[k]]
              for k in extra if all(i in ids for i, _ in pool.table[k])}
    records = opening_records(native, effect, opening, (2, 0), 974)
    if len(records) != 3560 or len(selected) != 352 or any(old[12772:13712]):
        raise ValueError("unexpected opening or no space")
    out = old + b"".join(convert.saturn_cells(pool.blobs[i]) for i in selected)
    out[10152:13712] = records
    struct.pack_into(">H", out, 214, 974)
    struct.pack_into(">7I", out, 216, 10152, 3560, 253888, 974*128, min(native), max(native), 356)
    struct.pack_into(">I", out, 276, 377*128)
    struct.pack_into(">I", out, 24, 417472 + 352*128)
    packed = pack_cd.zipbody(out)
    if (unpack(packed) != out or hashlib.sha256(packed).hexdigest() !=
            "9e23e622afb2c50af1d51b1801cd3e7c3057236e1bf3a517650e1ce2f608fcca"):
        raise ValueError("ST00 opening layout changed")
    if masked:
        packed = bytearray(packed)
        for pos in range(10152, 13712, 10):
            if int.from_bytes(packed[pos:pos+2], "big") not in native:
                packed[pos+2:pos+10] = b"\xff"*8
    return bytes(packed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--masked", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--st00-map", type=Path, help="ST00 mode using the full arcade opening VRAM dump")
    modes.add_argument("--st02", action="store_true", help="ST02 first observed opening, MVC810 source")
    args = parser.parse_args()
    if args.st00_map:
        opening = struct.unpack_from(">4096I", args.st00_map.read_bytes(), 0x28000)
        result = extend_st00(args.source.read_bytes(), convert.C.Gfx(), opening, masked=args.masked)
    elif args.st02:
        result = extend_st02(args.source.read_bytes(), convert.C.Gfx(), masked=args.masked)
    else:
        result = extend(args.source.read_bytes(), convert.C.Gfx(), masked=args.masked)
    with args.output.open("xb") as stream:
        stream.write(result)

