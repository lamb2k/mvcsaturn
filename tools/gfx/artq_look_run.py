#!/usr/bin/env python3
"""artq lane: build the look sheets (owner's eyes only, never committed). usage: artq_look_run.py OUTDIR   env as mixed_look.py plus FIT_CAP, ARTQ_CAP"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import artq_lib as Q, artq_lossy as AL, artq_shrink as SH, artq_look as K, cps2layers as C, mixed_plan as P

NL_A = (3, 150.0, "dark"); NL_B = (4, 150.0, "sil")
if __name__ == "__main__":
    out = sys.argv[1]; tiles = np.load(os.environ["AW_TILES"], mmap_mode="r"); regs = json.load(open(os.environ["AW_SETS"]))["regions"]
    gfx = C.Gfx(); rom = P.env()["rom"]; pals = Q.load_palettes(); V = {}
    for ci in sorted({j[4] for j in K.JOBS}):
        f = Q.Fighter(ci); pal = pals.get(ci)
        V[ci] = [None, K.ShrunkVariant(SH.Shrunk(f, (0.75, 0.75), "plain", pal)), K.TileVariant(f, AL.lossy(f, *NL_A[:2], NL_A[2], pal)[0]), K.TileVariant(f, AL.lossy(f, *NL_B[:2], NL_B[2], pal)[0])]
        print("built", ci, flush=True)
    labels = ["ARCADE (MAME)", "PLAIN 75% x 75% (art75, MVT5)", "FULL SIZE + near-lossless A (3px, outline exact)", "FULL SIZE + near-lossless B (4px, reaches 922)"]
    res = []
    for job in K.JOBS:
        outs, box, match, n = K.render_job(job, list(zip(labels, V[job[4]])), tiles, regs, gfx, rom); res.append((job, outs, box, match, n)); print(job[0], job[1], "objs", n, "match %.2f" % match, flush=True)
    K.sheets(out, res, labels)
