#!/usr/bin/env python3
"""lane disc3 (95): write census lists (common.txt, fighter_NN.txt, stage_N.txt, params.json) from the f8 host census, the way covan.py builds them (numpy, same attribution rule), with a delta for the fighter lists and one for the stage lists,
optionally leaving routes out (the routes of the fights a test uses, so the lists are not built from the fight they are tested on). HOST data in, game derived lists out (outside git).
usage: mklists.py --f8 DIR --allow rompack.allow --out DIR [--delta 0.25] [--delta-stage 0.25] [--common 0.5] [--minf 3] [--leave r1,r2] [--skip t001,t002]"""
import glob, os, argparse, json
import numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--f8", action="append", required=True); ap.add_argument("--allow", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--delta", type=float, default=0.25); ap.add_argument("--delta-stage", type=float, default=None); ap.add_argument("--common", type=float, default=0.5)
ap.add_argument("--minf", type=int, default=3); ap.add_argument("--leave", default=""); ap.add_argument("--skip", default="t001,t002")
a = ap.parse_args()
ds = a.delta if a.delta_stage is None else a.delta_stage
AL = open(a.allow, "rb").read()
core = np.array([AL[g * 8] & 1 for g in range(65536)], bool)
skip = set(x for x in (a.skip + "," + a.leave).split(",") if x)
F = []
for d in a.f8:
    for f in sorted(glob.glob(d + "/*.f8") + glob.glob(d + "/*/*.f8")):
        name = os.path.basename(f)[:-3]
        if name in skip: continue
        cur = None
        for l in open(f):
            w = l.split()
            if not w: continue
            if w[0] == "fight":
                cur = dict(stage=int(w[3]), chars=[int(x) for x in w[5:9]], g={}); F.append(cur)
            else:
                p = int(w[0]); m = int(w[3], 16)
                if m: cur["g"][p] = cur["g"].get(p, 0) | m
N = len(F)
M = np.zeros((N, 65536), np.uint8)
for i, x in enumerate(F):
    for p, m in x["g"].items():
        for k in range(64):
            if m >> k & 1: M[i, p * 64 + k] = 1
M[:, core] = 0
cnt = M.sum(0, dtype=np.int32); C = cnt >= a.common * N
CH = [set(x["chars"]) for x in F]; ST = np.array([x["stage"] for x in F])
os.makedirs(a.out, exist_ok=True)
def dump(nm, b):
    idx = np.nonzero(b)[0]; by = {}
    for g in idx: by[int(g) // 64] = by.get(int(g) // 64, 0) | (1 << (int(g) % 64))
    with open("%s/%s.txt" % (a.out, nm), "w") as fo:
        fo.write("# piece granule_mask_hex (64 bit, bit k = 64 byte granule k of the piece), %d granules\n" % len(idx))
        for p in sorted(by): fo.write("%d %x\n" % (p, by[p]))
    return len(idx)
sizes = {"common": dump("common", C)}
for c in sorted({c for s in CH for c in s}):
    rs = np.array([c in s for s in CH]); k = int(rs.sum()); v = np.where(C, 0, M[rs].sum(0, dtype=np.int32)); out = N - k
    sel = (v >= 1) if k < a.minf else ((v / k - ((cnt - v) / out if out else 0)) >= a.delta) & (v >= 1)
    sizes["fighter_%02d" % c] = dump("fighter_%02d" % c, sel)
for s in sorted(set(ST.tolist())):
    rs = ST == s; k = int(rs.sum()); v = np.where(C, 0, M[rs].sum(0, dtype=np.int32)); out = N - k
    sel = (v >= 1) if k < 2 else ((v / k - ((cnt - v) / out if out else 0)) >= ds) & (v >= 1)
    sizes["stage_%d" % s] = dump("stage_%d" % s, sel)
json.dump({"delta": a.delta, "delta_stage": ds, "common": a.common, "fights": N, "left_out": sorted(x for x in a.leave.split(",") if x)}, open(a.out + "/params.json", "w"))
print("fights %d, common %d granules; sizes (granules): %s" % (N, sizes["common"], {k: v for k, v in sizes.items()}))
