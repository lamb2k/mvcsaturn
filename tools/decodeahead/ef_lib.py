"""effects lane: readers for the dh trace (tools/gfx/dh_tap.lua) and the effect object trace (tools/gfx/ef_tap.lua). Evidence tools, outputs stay outside git."""
import struct, gzip

def open_any(p):
    return gzip.open(p, "rb") if p.endswith(".gz") else open(p, "rb")

def read_dh(path):
    b = open_any(path).read(); p = 0; out = []
    while p + 16 <= len(b):
        flip, frame, mode, stage, _, nobj, gf = struct.unpack_from("<IIHBBHH", b, p); p += 16
        st = []
        for k in range(4):
            idv, fl, fp, cur, tab, cat, anim, x, y = struct.unpack_from("<HHIIIBBHH", b, p); p += 22
            st.append(dict(id=idv, fl=fl, fp=fp, cur=cur, tab=tab, cat=cat, anim=anim, x=x, y=y))
        picks = b[p:p + 4]; p += 4
        objs = [struct.unpack_from("<HHHH", b, p + 8 * i) for i in range(nobj)]; p += 8 * nobj
        out.append(dict(flip=flip, frame=frame, mode=mode, stage=stage, gf=gf, st=st, picks=picks, objs=objs))
    return out

def read_ef(path):
    b = open_any(path).read(); p = 0; out = []
    while p + 12 <= len(b):
        flip, frame, n, _ = struct.unpack_from("<IIHH", b, p); p += 12
        fx = []
        for i in range(n):
            a, cur, tab, fp, tick, b47, _, idv, fl = struct.unpack_from("<IIIIHBBHH", b, p); p += 24
            fx.append(dict(a=a, cur=cur, tab=tab, fp=fp, tick=tick, b47=b47, id=idv, fl=fl))
        out.append(dict(flip=flip, frame=frame, fx=fx))
    return out

class Rom:
    def __init__(s, path=None):
        import os
        s.b = open(path or os.environ["AW_PROG"], "rb").read()
    def w(s, a): return (s.b[a] << 8) | s.b[a + 1] if a + 2 <= len(s.b) else 0
    def l(s, a): return (s.w(a) << 16) | s.w(a + 2)

def frame_keys(rom, f, bank):
    """tiles (18 bit codes) of the frame record f for a graphics bank 0..3 (dsim.c frame_keys, ARTWALK section 2)"""
    f &= 0xffffff
    if f < 0x100 or f + 12 > len(rom.b): return []
    ty, tot = rom.w(f), rom.w(f + 2)
    out = []
    if ty == 4: return out
    if ty == 0:
        if tot == 0 or tot > 200: return out
        attr = rom.w(f + 4)
        ents = [(rom.w(f + 10 + 2 * i), attr) for i in range(tot)]
    else:
        cnt = rom.w(f + 4) + 1
        if cnt > 200: return out
        ents = [(rom.w(f + 10 + 4 * i), rom.w(f + 12 + 4 * i)) for i in range(cnt)]
    for c16, attr in ents:
        c = c16 | (bank << 16); nx = ((attr >> 8) & 15) + 1; ny = ((attr >> 12) & 15) + 1
        for y in range(ny):
            for x in range(nx):
                out.append(((c & ~15) + ((c + x) & 15) + 16 * y) & 0x3ffff)
    return out
