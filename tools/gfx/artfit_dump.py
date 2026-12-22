#!/usr/bin/env python3
"""artfit lane (2026-11-17): expected tiles (records of u32 code + 128 B, from the tile ROM data, not from the file) for the extra and common MXnn.BIN files, for tools/gfx/mvt5_model/test_host.sh.
usage: artfit_dump.py OUTDIR CODES_DIR      writes eNN.bin for NN = 00 08 17 21 (character sets), 30 31 32 (CF0, CM, CV) and 40..49 (stages). env as artfit_mx.py"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, art75_lib as L
out, cdir = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True); E = L.setup(); T = E["tiles"]
def w(nn, codes):
    with open(os.path.join(out, "e%02d.bin" % nn), "wb") as f:
        for c in sorted(codes):
            if c < len(T): f.write(struct.pack(">I", c) + bytes(np.asarray(T[c])))
    print(nn, len(codes))
for c in (0, 8, 17, 21):
    ts = set(E["files"][c]["tiles"])
    if c in L.ALT: ts -= set(E["files"][L.ALT[c]]["tiles"])
    w(c, ts)
for nn, nm in [(30, "CF0"), (31, "CM"), (32, "CV")] + [(40 + s, "CS0%d" % s) for s in range(10)]:
    w(nn, {int(l.split()[0], 16) for l in open(os.path.join(cdir, nm + ".txt")) if l.strip()})
