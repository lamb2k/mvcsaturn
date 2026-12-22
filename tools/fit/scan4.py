#!/usr/bin/env python3
"""P1-slot character stats for a b2 run: tiles per frame in the character's own region, coverage growth. usage: scan4.py rundir CharName out.json"""
import sys, glob, json, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fitlib import *
run, name, out = sys.argv[1:4]
ch = json.load(open(os.path.join(os.environ.get("FIT_WORK", "work/fit"), "chars.json")))[name]; lo, hi = ch["lo"], ch["hi"]
cum = set(); per = []; curve = []; seen_frames = 0
for f in sorted(glob.glob(run + "/obj_*.bin")):
    n = int(f[-9:-4]); objs = parse_obj(open(f, "rb").read())
    t = [c for o in objs if o["pal"] in (0, 1, 2) for c in tile_codes(o) if lo <= c <= hi and not is_blank(c)]
    if t:
        per.append(len(t)); cum |= set(t); seen_frames += 1
        if seen_frames in (100, 250, 500, 750, 1000, 1250, 1500, 1750): curve.append((seen_frames, len(cum)))
json.dump(dict(per=per, curve=curve, uniq=len(cum), frames=seen_frames), open(out, "w"))
