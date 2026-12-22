#!/usr/bin/env python3
"""art75 lane (2026-11-16): coverage check of the T5 plans. For every index: each non blank tile of its file set (artz_sets.py: region plus every tile the walk reaches) is either stored full or lies inside a stored shrunk block
(of the file, or for an alternate of its base file). Prints missing tiles (must be 0) and the tiles left full. usage: art75_cover.py [--extras F]   env as mixed_plan.py plus ART75_SCAN"""
import sys, argparse
import art75_lib as L, mixed_plan as P
ap = argparse.ArgumentParser(); ap.add_argument("--extras", default="0.5"); a = ap.parse_args()
E = L.setup(); PL = L.plans(name_extras=float(a.extras)); bad = 0
for ci in L.ALL_CI:
    p = PL[ci]; T = E["files"][ci]["tiles"]; cov = set(p["full"])
    for b in p["shrunk"]: cov.update(P.block_tiles(b))
    if ci in L.ALT:
        for b in PL[L.ALT[ci]]["shrunk"]: cov.update(P.block_tiles(b))
        cov |= PL[L.ALT[ci]]["full"]
    miss = [t for t in T if t not in cov and L.nonblank(t)]
    print("%-16s tiles in file set %6d  stored full %4d  shrunk blocks %5d  MISSING %d" % (L.LABEL[ci], len(T), len(p["full"]), len(p["shrunk"]), len(miss))); bad += len(miss)
print("total missing", bad); sys.exit(1 if bad else 0)
