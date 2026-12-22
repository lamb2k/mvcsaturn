#!/usr/bin/env python3
"""Working-set windows: unique solid sprite tiles over 60/300/900-frame windows, whole-run union, zlib size of the whole-run set. usage: scan3.py rundir out.json"""
import sys, glob, json, os, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fitlib import *
run, out = sys.argv[1], sys.argv[2]
fr = []
for f in sorted(glob.glob(run + "/obj_*.bin")):
    objs = parse_obj(open(f, "rb").read())
    s = {c for o in objs for c in tile_codes(o) if not is_blank(c)}
    fr.append(s)
fr = [s for s in fr if len(s) >= 150]  # fight frames only
res = {}
for W in (60, 300, 900):
    m = 0
    for i in range(0, max(1, len(fr) - W + 1), 30):
        u = set().union(*fr[i:i + W]); m = max(m, len(u))
    res[W] = m
u = set().union(*fr)
raw = b"".join(tile_bytes(c) for c in sorted(u))
res["union"] = len(u); res["zlib"] = len(zlib.compress(raw, 9)); res["frames"] = len(fr)
json.dump(res, open(out, "w"))
