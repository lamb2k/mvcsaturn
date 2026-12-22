"""Ink extents of CPS2 sprite blocks from the graphics region (host audit only, the region is game data and stays outside git; pen 15 is transparent). Used by hud_check.py --gfx."""
import mmap

class Ink:
    def __init__(self, path):
        f = open(path, "rb"); self.g = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ); self.t = {}; self.b = {}

    def tile(self, code):
        """-> (first, end) ink column of one 16 x 16 tile, or None when blank"""
        if code in self.t: return self.t[code]
        raw = self.g[code * 128:code * 128 + 128]; cols = set()
        for y in range(16):
            for h in range(2):
                q = raw[y * 8 + h * 4:y * 8 + h * 4 + 4]
                for x in range(8):
                    m = 0x80 >> x
                    if ((q[3] & m != 0) << 3 | (q[2] & m != 0) << 2 | (q[1] & m != 0) << 1 | (q[0] & m != 0)) != 15: cols.add(h * 8 + x)
        v = (min(cols), max(cols) + 1) if cols else None
        self.t[code] = v; return v

    def block(self, code, nx, ny, fx):
        """-> (first, end) ink column inside a block of nx x ny tiles (same tile choice as MAME and sat_gfx.c), mirrored when flipped"""
        k = (code, nx, ny, fx)
        if k in self.b: return self.b[k]
        l = r = None
        for by in range(ny):
            for bx in range(nx):
                c = self.tile(((code & ~0xf) + ((code + bx) & 0xf) + 0x10 * by) & 0x3ffff)
                if c is None: continue
                a, e = bx * 16 + c[0], bx * 16 + c[1]
                l = a if l is None else min(l, a); r = e if r is None else max(r, e)
        v = None if l is None else ((16 * nx - r, 16 * nx - l) if fx else (l, r))
        self.b[k] = v; return v
