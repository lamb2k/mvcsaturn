#!/usr/bin/env python3
"""Per-run frame stats from obj_*.bin dumps -> JSON (frame stats + per-code frame counts). usage: scan_run.py rundir out.json"""
import sys, glob, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fitlib import *
run, out = sys.argv[1], sys.argv[2]
frames = sorted(glob.glob(run + "/obj_*.bin"))
codes = {}; stats = []
for f in frames:
    n = int(f[-9:-4]); objs = parse_obj(open(f, "rb").read())
    tl = [c for o in objs for c in tile_codes(o)]
    nb = [c for c in tl if not is_blank(c)]
    for c in set(nb): codes[c] = codes.get(c, 0) + 1
    stats.append(dict(f=n, objs=len(objs), tiles=len(tl), solid=len(nb), uniq=len(set(nb)), pals=len({o["pal"] for o in objs})))
json.dump(dict(stats=stats, codes={str(k): v for k, v in codes.items()}), open(out, "w"))
