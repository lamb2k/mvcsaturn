#!/usr/bin/env python3
"""fullart lane (2026-11-16): expected tiles of one full size MXnn.BIN for the host and model tests: records of (u32 code, 128 B) big endian, from the tile ROM data and the plan (not from the file),
so a decoder bug cannot hide in a shared reader. usage: mvt5_dump.py CI OUT.bin   env as artq_full.py (art75/env.sh)"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, mixed_plan as P, art75_build as B
ci = int(sys.argv[1]); p = P.plan(ci, dict(P.RULES["tiers"]["T0_full"])); codes, tb, blocks, vtop = B.layout(p)
with open(sys.argv[2], "wb") as f:
    for c, t in zip(codes, tb):
        if t is not None: f.write(struct.pack(">I", c) + bytes(t))
print(ci, len(codes), "codes")
