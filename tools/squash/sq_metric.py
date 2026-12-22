#!/usr/bin/env python3
"""squash lane: HOST numbers for the look test. Reference = the MAME still area averaged to 352 wide (the best a 352 picture can do). For every method: share of pixels within summed RGB distance 48 of it,
mean absolute error per channel, and the share of dark-to-light edges (horizontal gradient > 96) kept (sharpness ratio = edge energy of the method / of the reference). usage: sq_metric.py CAPDIR FRAME..."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
import sq_frame as Q, sq_methods as M
def edge(a): return float(np.abs(np.diff(a.astype(int), axis=1)).sum(2).mean())
if __name__ == "__main__":
    d = sys.argv[1]
    for fr in sys.argv[2:]:
        F = Q.Frame(d, fr); F.pick_bank()
        still = F.still; ref, _ = M.layer_area(still, np.ones((224, 384), bool))
        for m in ("crop", "offline", "nearest", "hw"):
            img = M.render(F, m)
            if m == "crop": ref_m = still[:, 16:368]
            else: ref_m = ref
            dd = np.abs(img.astype(int) - ref_m.astype(int)).sum(2)
            print(fr, m, "within48 %.1f%%" % (100 * (dd <= 48).mean()), "MAE %.2f" % (dd.mean() / 3), "edge ratio %.3f" % (edge(img) / edge(ref_m)))
