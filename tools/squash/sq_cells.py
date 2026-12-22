#!/usr/bin/env python3
"""squash lane: how many distinct 16 x 16 characters do the scroll layers of one MAME frame need, as the stage pack stores them (original), with the world squashed by dropping every 12th column
(index preserving) and with a true colour area filter 12 -> 11 columns (what a good offline shrink gives before any 16 colour quantisation: an upper bound on distinct characters, no flip folding).
HOST, one frame of one stage, the whole 64 x 64 map of each layer.  usage: sq_cells.py CAPDIR FRAME"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, sq_frame as Q
from stages_path import C
def uniq_rgb(rgb, mk, cs):
    H, W = mk.shape; W2 = W // cs * cs; H2 = H // cs * cs
    a = np.where(mk[..., None], rgb, 0)[:H2, :W2]; m = mk[:H2, :W2]
    cells = a.reshape(H2 // cs, cs, W2 // cs, cs, 3).transpose(0, 2, 1, 3, 4).reshape(-1, cs * cs * 3)
    mm = m.reshape(H2 // cs, cs, W2 // cs, cs).transpose(0, 2, 1, 3).reshape(-1, cs * cs).any(1)
    cells = cells[mm]; return len(cells), len(np.unique(cells, axis=0))
if __name__ == "__main__":
    F = Q.Frame(sys.argv[1], sys.argv[2])
    W = np.zeros((11, 12))
    for j in range(11):
        a, b = j * 12 / 11, (j + 1) * 12 / 11
        for i in range(12): W[j, i] = max(0, min(b, i + 1) - max(a, i))
    W /= W.sum(1, keepdims=True)
    for L in (1, 2):
        pens, grp = C.layer_pens(F.cap, Q.gfx(), L)
        rgb = F.cap.pal[(grp.astype(int) + C.LAYER_PAL[L]) * 16 + pens]; mk = pens != 15
        n0 = uniq_rgb(rgb, mk, 16)
        cols = np.array([i for i in range(rgb.shape[1]) if i % 12 != 11]); n1 = uniq_rgb(rgb[:, cols], mk[:, cols], 16)
        s = rgb.shape[1] // 12 * 12; H = rgb.shape[0]
        r = rgb[:, :s].astype(float).reshape(H, s // 12, 12, 3); m = mk[:, :s].reshape(H, s // 12, 12)
        rr = np.einsum("ji,ykic->ykjc", W, r * m[..., None]); mm = np.einsum("ji,yki->ykj", W, m.astype(float))
        out = np.where(mm[..., None] > 0.01, rr / np.maximum(mm[..., None], 1e-6), 0).round().astype(np.uint8).reshape(H, -1, 3)
        n2 = uniq_rgb(out, (mm >= 0.5).reshape(H, -1), 16)
        print("scroll", L + 1, "16x16 characters non-blank / distinct: original", n0, "nearest drop", n1, "filtered", n2)
