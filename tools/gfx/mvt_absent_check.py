#!/usr/bin/env python3
"""fit2 lane: a code the source MVT5 file does not hold must read as absent (-1) from the MVT6 file, also inside a bridged gap (the loader then asks the next file; a blank answer would hide that file's tile).
usage: mvt_absent_check.py SRC_MVT5.BIN RCMAP_FILE   (rcmap6 output of the MVT6 file: records u32 code, s8 rc, 128 bytes when rc is 1)"""
import sys, struct
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import numpy as np
from mvt5_to6 import segs_of
import art75_build as A
blob = open(sys.argv[1], "rb").read(); segs = [(lo, n) for lo, n, k in segs_of(blob)]; tile = A.read(blob)[0]
rc = open(sys.argv[2], "rb").read(); p = 0; ok = bad = gap = 0
def inside(c): return any(lo <= c < lo + n for lo, n in segs)
while p + 5 <= len(rc):
    c = struct.unpack_from(">I", rc, p)[0]; r = struct.unpack_from("b", rc, p + 4)[0]; p += 5 + (128 if r == 1 else 0)
    if not inside(c):
        gap += 1
        if r == -1: ok += 1
        else: bad += 1
    else:
        t = tile(c); want = 0 if t is None else 1      # blank (0) or decoded (1) inside the source segments
        if r != want and not (want == 0 and r == 0): bad += 1
print("%s: codes outside the source segments %d, absent %d, other answers %d" % (sys.argv[1].split("/")[-1], gap, ok, bad)); sys.exit(1 if bad else 0)
