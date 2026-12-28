#!/usr/bin/env python3
"""fit lane (2026-11-16): decode a frame record into drawable blocks and composite it. Formats: docs/notes/ARTWALK.md section 2 (frame record, offset table, attribute); the placement and flip bits are read here.
frame_blocks(rom, fp) -> [(code16, attr, x, y)]   x, y = block origin in pixels relative to the fighter's position (offset table: flag 0 = absolute (x,y) word pairs; flag != 0 = first pair absolute, then signed byte steps
between the origins, read as cumulative; checked by composing frames and looking at them, see FIT-TRUTH.md)
tile_pixels(tile_128B) -> 16x16 uint8 pens (0 = transparent, 1..15 pen+1)"""
import struct, numpy as np

def frame_blocks(rom, f):
    f &= 0xffffff
    ty, tot = rom.w(f), rom.w(f + 2)
    if ty == 4: return []
    if ty == 0:
        n = tot; attr = rom.w(f + 4); a2 = rom.l(f + 6)
        ents = [(rom.w(f + 10 + 2 * i), attr) for i in range(n)]
    else:
        n = rom.w(f + 4) + 1; a2 = rom.l(f + 6)
        ents = [(rom.w(f + 10 + 4 * i), rom.w(f + 12 + 4 * i)) for i in range(n)]
    flag = rom.w(a2); pos = []
    if flag == 0:
        for i in range(n): pos.append((rom.sw(a2 + 2 + 4 * i), rom.sw(a2 + 4 + 4 * i)))
    else:
        x, y = rom.sw(a2 + 2), rom.sw(a2 + 4); pos.append((x, y))
        for i in range(n - 1):
            dx, dy = struct.unpack(">bb", rom.b[a2 + 6 + 2 * i: a2 + 8 + 2 * i]); x += dx; y += dy; pos.append((x, y))
    return [(c, a, px, py) for (c, a), (px, py) in zip(ents, pos)]

def tile_pixels(t):
    b = np.frombuffer(t, np.uint8).reshape(16, 8)
    out = np.zeros((16, 16), np.uint8); out[:, 0::2] = b >> 4; out[:, 1::2] = b & 15
    return out

def composite(rom, f, bank, tiles, nb=None):
    """-> (canvas pens, x0, y0): blocks placed at their origins; flip bits 5 (x) and 6 (y) of the attribute applied inside the block"""
    bl = frame_blocks(rom, f)
    if not bl: return None
    xs = []; 
    for c, a, x, y in bl:
        nx, ny = ((a >> 8) & 15) + 1, ((a >> 12) & 15) + 1; xs.append((x, y, x + 16 * nx, y + 16 * ny))
    x0 = min(v[0] for v in xs); y0 = min(v[1] for v in xs); x1 = max(v[2] for v in xs); y1 = max(v[3] for v in xs)
    cv = np.zeros((y1 - y0, x1 - x0), np.uint8)
    for c, a, x, y in bl:
        nx, ny = ((a >> 8) & 15) + 1, ((a >> 12) & 15) + 1; fx, fy = (a >> 5) & 1, (a >> 6) & 1
        code = c | bank
        for ty in range(ny):
            for tx in range(nx):
                t = (code & ~15) + ((code + tx) & 15) + 16 * ty
                px = tile_pixels(bytes(np.asarray(tiles[t]))) if t < len(tiles) else np.zeros((16, 16), np.uint8)
                dx = (nx - 1 - tx) if fx else tx; dy = (ny - 1 - ty) if fy else ty
                if fx: px = px[:, ::-1]
                if fy: px = px[::-1, :]
                yy, xx = y - y0 + 16 * dy, x - x0 + 16 * dx
                sub = cv[yy:yy + 16, xx:xx + 16]; m = px != 0
                sub[m] = px[m]
    return cv, x0, y0
