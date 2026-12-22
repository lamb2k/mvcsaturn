#!/usr/bin/env python3
"""CPS2 layer reference model (no VDP2) against MAME's sprites-hidden stills, with the raster segments (stages2). Every in-fight cap of every run of the
given stages is drawn by cps2layers.render_reference_segs and compared; changed-pixel share by the lookdiff rule (any channel over 24).
usage: ref_check.py [stage ...]     env STG_WORK, STG_GFX
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2layers as C
import evidence as E

g = C.Gfx()
for st in [int(x) for x in sys.argv[1:]] or range(12):
    n = bad = 0
    worst = 0.0
    for r in E.runs_of(st):
        nb = r.normal_bases()
        for fr in r.caps:
            cap = r.cap_state(fr)
            if any(cap.a[1 + L] not in nb[L] for L in range(3)):
                continue     # effect frame: the stage coverage does not apply, the reference model itself does (checked separately)
            img = C.render_reference_segs(cap, g, r.tl.segments(fr))
            ref = np.array(Image.open("%s/snap/cap_%05d.png" % (r.dir, fr)).convert("RGB"))
            d = np.abs(img.astype(int) - ref.astype(int)).max(axis=2) > 24
            n += 1
            worst = max(worst, float(d.mean()) * 100)
            bad += 1 if d.any() else 0
    print("stage %2d reference model with raster segments: %d frames, %d changed, worst %.4f%%" % (st, n, bad, worst), flush=True)
