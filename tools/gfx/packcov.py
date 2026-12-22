#!/usr/bin/env python3
"""Does a stage pack (MVSP v1) cover the tiles a MAME frame shows? Reads cap.lua's vram_N.bin and regs_N.txt; for each scroll layer counts the visible map cells whose tile code is
missing from the pack's code table (those draw blank on the Saturn). usage: packcov.py PACK CAPDIR FRAME..."""
import struct, sys
import numpy as np
pk = open(sys.argv[1], "rb").read(); d = sys.argv[2]
def b16(o): return struct.unpack_from(">H", pk, o)[0]
def b32(o): return struct.unpack_from(">I", pk, o)[0]
lrs = b32(0x14)
codes = []
for L in range(3):
    r = 0x20 + L * lrs
    fmt, s3, nc, ct, lo, hi = pk[r + 4], pk[r + 3], b32(r + 0x20), b32(r + 8), b32(r + 0x18), b32(r + 0x1c)
    per = 4 if s3 else 1
    rec = 2 + 2 * per
    have = set()
    if fmt == 0:
        for c in range(lo, hi + 1):
            if b16(ct + 2 * (c - lo) * per) != 0xFFFF: have.add(c)
    else:
        for i in range(nc): have.add(b16(ct + i * rec))
    codes.append(have)
for fr in sys.argv[3:]:
    v = np.frombuffer(open(f"{d}/vram_{int(fr):05d}.bin", "rb").read(), dtype=">u2")
    regs = [int(x, 16) for x in open(f"{d}/regs_{int(fr):05d}.txt").read().split("\n")[0].split()[1:]]
    out = []
    for L in range(3):
        cell = (8, 16, 32)[L]
        base = ((regs[1 + L] << 8) & 0x3ffff) // 2
        wx, wy = regs[6 + 2 * L] + 64, regs[7 + 2 * L] + 16
        miss = tot = 0
        for r in range(-(-224 // cell) + 1):
            for c in range(-(-384 // cell) + 1):
                rr, cc = ((wy // cell) + r) & 63, ((wx // cell) + c) & 63
                if L == 0: idx = (rr & 0x1f) + (cc << 5) + ((rr & 0x20) << 6)
                elif L == 1: idx = (rr & 0x0f) + (cc << 4) + ((rr & 0x30) << 6)
                else: idx = (rr & 7) + (cc << 3) + ((rr & 0x38) << 6)
                code = int(v[base + idx * 2])
                tot += 1
                if code not in codes[L]: miss += 1
        out.append(f"s{L+1} {miss}/{tot}")
    print("frame", fr, *out)
