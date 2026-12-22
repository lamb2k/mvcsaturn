#!/usr/bin/env python3
"""fit2 lane: expected tiles of a source MVT5 file as records of (u32 code, 128 B) big endian, for test_mvt6 and the SH-2 model (rcmap6). The tiles come from the MVT5 reference reader (art75_build.read), which the
fullart and fastcodec lanes checked against the tile ROM plan, so a bug of the MVT6 reader or writer cannot hide in a shared reader. usage: mvt_expect.py SRC_MVT5.BIN OUT.bin"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art75_build as A
from mvt5_to6 import segs_of
blob = open(sys.argv[1], "rb").read(); tile = A.read(blob)[0]; n = 0
with open(sys.argv[2], "wb") as f:
    for lo, cnt, k in segs_of(blob):
        for c in range(lo, lo + cnt):
            t = tile(c)
            if t is not None: f.write(struct.pack(">I", c) + bytes(t)); n += 1
print(os.path.basename(sys.argv[1]), n, "tiles")
