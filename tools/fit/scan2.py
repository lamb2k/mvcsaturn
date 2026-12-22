#!/usr/bin/env python3
"""Per-run per-frame metrics plus a VDP1 texture-cache model (LRU of 16x16 4bpp tiles, 128 B each).
usage: scan2.py rundir out.json. MAME-captured object lists; the cache is MODELLED."""
import sys, glob, json, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fitlib import *
run, out = sys.argv[1], sys.argv[2]
CAPS = (1536, 2048, 3072, 3584)
lru = {k: collections.OrderedDict() for k in CAPS}
miss = {k: [] for k in CAPS}
rows = []; cum = set(); cumcurve = []
prev = set()
for f in sorted(glob.glob(run + "/obj_*.bin")):
    n = int(f[-9:-4]); objs = parse_obj(open(f, "rb").read())
    codes = []; area = 0; p1 = []
    for o in objs:
        for c in tile_codes(o):
            if not is_blank(c): codes.append(c)
        area += o["nx"] * o["ny"]
    s = set(codes)
    rows.append((n, len(objs), area, len(codes), len(s), len({o["pal"] for o in objs}), len(s - prev)))
    prev = s
    cum |= s
    if n % 100 == 0: cumcurve.append((n, len(cum)))
    for k in CAPS:
        c = lru[k]; m = 0
        for t in s:
            if t in c: c.move_to_end(t)
            else:
                m += 1; c[t] = 1
                if len(c) > k: c.popitem(last=False)
        miss[k].append(m)
json.dump(dict(rows=rows, cum=cumcurve, miss=miss), open(out, "w"))
