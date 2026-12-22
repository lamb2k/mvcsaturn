"""Rebuild the experimental Stage 2, 5, 6 or selection scroll pack from private inputs.

Supply the original ST02.BIN, ST05.BIN, ST06.BIN or SC01.BIN and set STG_WORK or STG_GFX as for convert.py.
Run pack_gate.py and stage_gate.py source on the output before testing.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zlib

import convert
from reorder_s3 import swap_runs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gfx"))
import pack_cd

SOURCE = "2e903159da81f08b9b405cba1cdc30eeab82a8782dfbfac0d3e3ff664b689397"
RESULT = "66013c66ab1e61b06b5ac302601163d2a93f02d3a5889ad3fa994670706f1d19"


# Source and output pins bind the layout, swap indices and unused VRAM span.
STAGE2 = "a6fb3291ac46d9198231bb320bd6864556dcb12c28fc8ca00e40b3f1fbea96ee"
STAGE6 = "fefba8b07ab06407aac4eca2a5bc032f9c171cf5df54d64b829e3a326ede588d"
LAYOUTS = {
    STAGE6: ("6057044c2c355952d599536934c1ddd1cd76df1243d0167dc96dbc1f581dbec1",
             18432, 23, (713, 1164, 16), 0x7a780),
    STAGE2: ("a00cac19b4e48d0804608b1b5cc38e7a778a5668b9ca750722b56d788aec422d",
             12288, 20, (94, 1788, 16), 0x5ed00),
    SOURCE: (RESULT, 18432, 25, (436, 1, 16), 0x1c200),
    "33fec91acbda0eade8c0274eef33c23245660fac15645e0ceb983ad5888b159e":
        ("1a2010cdaa1709c46b7223aeff1a7d143a5b8ee37ac0580b28f4357a828a1a92",
         6144, 11, (215, 1011, 8), 0x60000),
}


def rebuild(source):
    digest = hashlib.sha256(source).hexdigest()
    layout = LAYOUTS.get(digest)
    if layout is None:
        raise ValueError("unexpected scroll pack layout")
    expected, head, count, swap, spare = layout
    chunks = struct.unpack_from(f">{count}H", source, head + 16)
    data = bytearray(source[:head])
    data[31] &= ~4
    pos = head + 2048
    for sectors in chunks:
        end = pos + sectors * 2048
        data.extend(zlib.decompress(source[pos:end], -15))
        pos = end
    if pack_cd.zipbody(data) != source:
        raise ValueError("source compression mismatch")

    if digest == STAGE6:
        # Code 32 is an intentional blank. Rebuild its name without adding
        # a character, moving the two following index tables by four bytes.
        small = convert.LayerPool(0, convert.C.Gfx())
        for code, _ in struct.iter_unpack(">HH", data[488:8372]):
            small.add_code(code)
        if convert.build_tables(small, None, 0)[-1] != data[488:8372]:
            raise ValueError("unexpected Stage 6 Scroll 1 index")
        small.add_code(32)
        fmt, lo, hi, n, index = convert.build_tables(small, None, 0)
        if (32 not in small.blank_codes or small.char_blob() != data[18432:81504]
                or fmt != 1 or len(index) != 7888):
            raise ValueError("unexpected Stage 6 blank")
        data[8376:16698] = data[8372:16694]
        data[488:8376] = index
        struct.pack_into(">I", data, 44, len(index))
        struct.pack_into(">3I", data, 56, lo, hi, n)
        struct.pack_into(">I", data, 128, 8376)
        struct.pack_into(">I", data, 216, 13128)

    layer = 32 + 2 * 88
    table, length, body, size = struct.unpack_from(">4I", data, layer + 8)
    pool = convert.LayerPool(2, convert.C.Gfx())
    for code, *_ in struct.iter_unpack(">5H", data[table:table+length]):
        pool.add_code(code)
    if pool.char_blob() != data[body:] or convert.build_tables(pool, None, 2)[-1] != data[table:table+length]:
        raise ValueError("source patterns or mappings differ")
    if digest == STAGE2:
        # Stage 2 also needs the solid fill and Scroll 3 palette group 31.
        pool.add_code(0x901)
        cram = struct.unpack_from(">I", source, 16)[0]
        if data[cram+95] != 255 or 89 in data[cram:cram+96]:
            raise ValueError("unexpected Stage 2 palette layout")
        data[cram+95] = 89
    for first in (0x137d, 0x13ad):
        for code in range(first, first + 6):
            pool.add_code(code)
    fmt, lo, hi, count, names = convert.build_tables(pool, None, 2)
    # Trading two runs saves one padded sector without changing any names' pixels.
    names, patterns = swap_runs(names, pool.char_blob(), *swap)
    extra = len(patterns) - size
    if fmt != 1 or table + len(names) > head or extra != 3072:
        raise ValueError("unexpected table or character budget")
    data[table:table+len(names)] = names
    data[body:] = patterns
    struct.pack_into(">H", data, layer+6, len(pool.blobs))
    struct.pack_into(">I", data, layer+12, len(names))
    struct.pack_into(">4I", data, layer+20, len(patterns), lo, hi, count)
    # Stage 5 uses A0 after Scroll 1. Selection uses the unused start of B1.
    # Stages 2 and 6 need a third piece after Scroll 1 in B0 and B1 respectively.
    piece = layer + (72 if digest in (STAGE2, STAGE6) else 64)
    if any(data[piece:piece+8]):
        raise ValueError("occupied Scroll 3 piece")
    struct.pack_into(">II", data, piece, spare, extra)
    struct.pack_into(">I", data, 24, struct.unpack_from(">I", source, 24)[0] + extra)
    pieces = [[struct.unpack_from(">II", data, 32+88*i+56+8*j) for j in range(4)] for i in range(3)]
    cycles = convert.cycle_words(dict(chars=pieces))
    n, start = struct.unpack_from(">HI", source, 10)
    for pos in range(start, start+4*n, 4):
        reg = struct.unpack_from(">H", source, pos)[0]
        if reg in range(16, 32, 2):
            struct.pack_into(">H", data, pos+2, cycles[(reg-16)//2])
    result = pack_cd.zipbody(data)
    if len(result) != len(source) or hashlib.sha256(result).hexdigest() != expected:
        raise ValueError("unverified output")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = rebuild(args.source.read_bytes())
    with args.output.open("xb") as stream:
        stream.write(payload)
