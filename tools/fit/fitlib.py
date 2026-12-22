"""Shared helpers for the fit lane: CPS2 object decode, tile decode, blank test. No game data in here."""
import struct, glob, os, mmap
GFX = os.path.join(os.environ.get("FIT_WORK", "work/fit"), "regions", "gfx.bin")
_g = None
def gfx():
    global _g
    if _g is None:
        f = open(GFX, "rb"); _g = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    return _g

def parse_obj(d):
    """8 KB object RAM -> list of (x, y, prio, nx, ny, pal, code, flipx, flipy)"""
    out = []
    for i in range(0, len(d), 8):
        x, y, code, attr = struct.unpack(">HHHH", d[i:i + 8])
        if y >= 0x8000 or (attr & 0xff00) == 0xff00:
            break
        code |= (y & 0x6000) << 3
        out.append(dict(x=x & 0x3ff, y=y & 0x3ff, prio=(x >> 13) & 7, nx=((attr >> 8) & 0xf) + 1, ny=((attr >> 12) & 0xf) + 1,
                        pal=attr & 0x1f, code=code, fx=(attr >> 5) & 1, fy=(attr >> 6) & 1))
    return out

def tile_codes(o):
    """MAME cps2_render_sprites tile selection: row of 16 wraps within code & ~0xf."""
    base = o["code"]
    return [(base & ~0xf) + ((base + bx) & 0xf) + 0x10 * by for by in range(o["ny"]) for bx in range(o["nx"])]

def tile_bytes(code):
    return gfx()[code * 128:code * 128 + 128]

def tile_px(code):
    raw = tile_bytes(code); px = []
    for y in range(16):
        row = []
        for g in range(2):
            b = raw[y * 8 + g * 4: y * 8 + g * 4 + 4]
            for x in range(8):
                m = 0x80 >> x
                row.append((b[3] & m != 0) << 3 | (b[2] & m != 0) << 2 | (b[1] & m != 0) << 1 | (b[0] & m != 0))
        px.append(row)
    return px

_blank = {}
def is_blank(code):
    """True if every pixel is the transparent pen 15."""
    v = _blank.get(code)
    if v is None:
        v = all(p == 15 for r in tile_px(code) for p in r); _blank[code] = v
    return v
