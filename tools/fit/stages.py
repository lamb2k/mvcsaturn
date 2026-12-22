#!/usr/bin/env python3
"""Scroll-layer census per stage from vram_*.bin dumps (MAME) of the sg_<stage> runs. Cell counts are MODELLED conversions to VDP2 8x8 4bpp cells (32 B).
-> stages.json"""
import sys, glob, json, os, struct, mmap
WORK = os.environ.get("FIT_WORK", "work/fit")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "kit", "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2_tiles as T
from fitlib import gfx
raw = gfx()
SEC = {"s1": 1, "s2": 2, "s3": 3}
BASE = {"s1": 0x8000, "s2": 0xc000, "s3": 0x10000}
cache = {}
def cells(sec, code):
    k = (sec, code)
    if k in cache: return cache[k]
    pl, vis = T.payload(raw, sec, code)
    cs = [pl[i:i + 32] for i in range(0, len(pl), 32)] if vis else []
    cache[k] = cs; return cs
def flips(c):
    # 8x8 4bpp packed: 4 bytes per row; canonical under H/V flip
    rows = [c[i:i + 4] for i in range(0, 32, 4)]
    def px(r): return [b for x in r for b in ((x >> 4) & 15, x & 15)]
    p = [px(r) for r in rows]
    def pk(p): return b"".join(bytes(((r[i] << 4) | r[i + 1]) for i in range(0, 8, 2)) for r in p)
    v = [pk(p), pk([r[::-1] for r in p]), pk(p[::-1]), pk([r[::-1] for r in p[::-1]])]
    return min(v)
out = {}
for st in range(12):
    files = sorted(glob.glob(f"{WORK}/runs/sg_{st}{'b' if st == 7 else ''}/vram_*.bin"))
    d = {}
    for lay in ("s1", "s2", "s3"):
        codes = set(); pals = set(); ent = 0; nzpos = []
        for f in files:
            v = open(f, "rb").read()
            e = struct.unpack(">8192H", v[BASE[lay]:BASE[lay] + 0x4000])
            for i in range(0, 8192, 2):
                code, attr = e[i], e[i + 1]
                if lay == "s1": key = code
                else: key = code
                if cells(SEC[lay], key):
                    codes.add(key); pals.add(attr & 0x1f)
        allc = [c for k in codes for c in cells(SEC[lay], k)]
        u = set(allc); uf = {flips(c) for c in u}
        d[lay] = dict(codes=len(codes), cells=len(allc), unique_cells=len(u), unique_cells_flip=len(uf), pals=len(pals),
                      bytes_unique_flip=len(uf) * 32)
    out[st] = d
    print(st, {k: (v["codes"], v["unique_cells_flip"], v["pals"]) for k, v in d.items()}, "KB", sum(v["bytes_unique_flip"] for v in d.values()) // 1024, flush=True)
json.dump(out, open(WORK + "/stages.json", "w"), indent=1)
