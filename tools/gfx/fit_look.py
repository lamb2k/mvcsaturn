#!/usr/bin/env python3
"""fit lane (2026-11-16): look stills for the sharpness decision. From one MAME capture (fit_cap.lua: still, object RAM, palette, CPS registers, scroll RAM) it
  1. draws the sprite objects itself (tile data tiles.npy, palette dump) and calibrates the screen offset against the still,
  2. takes the objects of one fighter (tile code inside the fighter's region), resamples each object (a block of nx x ny tiles, the unit the art is shared in) in the index domain to a stored scale (sx, sy),
     and stretches it back to its original size with nearest neighbour, as a VDP1 scaled sprite draws a stored texture,
  3. puts it over the unchanged background: the still itself, with the pixels of the fighter's objects replaced by the scroll layers only (tools/stages/cps2layers.py reference renderer).
Output 2x nearest neighbour PNGs. Derived game art: stills stay outside git (owner's eyes only).
usage (module): see fit_look_run.py"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stages"))
import numpy as np
from PIL import Image
import fit_frame as F, fit_scale as S

def u16(b): return np.frombuffer(b, dtype=">u2")

def objects(obj_bin):
    w = u16(obj_bin); out = []
    for i in range(0, len(w) - 3, 4):
        xw, yw, code, attr = (int(v) for v in w[i:i + 4])
        if (attr & 0xff00) == 0xff00: break
        out.append(dict(i=i // 4, x=xw & 0x3ff, y=yw & 0x3ff, code=code + ((yw & 0x6000) << 3), nx=((attr >> 8) & 15) + 1, ny=((attr >> 12) & 15) + 1,
                        fx=(attr >> 5) & 1, fy=(attr >> 6) & 1, pal=attr & 31, xw=xw))
    return out

def tile_ids(o):
    """tile code of each (tx, ty) of the block, flips applied as the CPS sprite loop does"""
    ids = {}
    for ty in range(o["ny"]):
        for tx in range(o["nx"]):
            if o["fx"] or o["fy"]:
                ids[(tx, ty)] = o["code"] + ((o["nx"] - 1 - tx) if o["fx"] else tx) + 0x10 * ((o["ny"] - 1 - ty) if o["fy"] else ty)
            else:
                ids[(tx, ty)] = (o["code"] & ~15) + ((o["code"] + tx) & 15) + 16 * ty
    return ids

def block_pens(o, tiles):
    """-> pens (0 transparent, 1..15 = pen + 1) of the block, flips applied, (16 ny, 16 nx)"""
    cv = np.zeros((16 * o["ny"], 16 * o["nx"]), np.uint8)
    for (tx, ty), t in tile_ids(o).items():
        px = F.tile_pixels(bytes(np.asarray(tiles[t]))) if t < len(tiles) else np.zeros((16, 16), np.uint8)
        if o["fx"]: px = px[:, ::-1]
        if o["fy"]: px = px[::-1, :]
        cv[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16] = px
    return cv

def place(o, ox, oy):
    """screen origin of the block (top left), wrapped to a signed 10 bit value"""
    x = (o["x"] + ox) & 0x3ff; y = (o["y"] + oy) & 0x3ff
    if x > 0x1ff: x -= 0x400
    if y > 0x1ff: y -= 0x400
    return x, y

def colorize(pens, pal, group):
    rgb = np.zeros(pens.shape + (3,), np.uint8); m = pens != 0
    idx = group * 16 + (pens.astype(np.int32) - 1)
    rgb[m] = pal[idx[m]]
    return rgb, m

def draw(canvas, mask, rgb, m, x, y):
    H, W = canvas.shape[:2]; h, w = m.shape
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1: return
    sm = m[y0 - y:y1 - y, x0 - x:x1 - x]; sr = rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    canvas[y0:y1, x0:x1][sm] = sr[sm]; mask[y0:y1, x0:x1] |= sm

def render(objs, tiles, pal, ox, oy, shrink=None, W=384, H=224):
    """paint objects in list order (the last object is on top, checked against a still) -> (rgb canvas, coverage mask); shrink = (sx, sy) stores each block at that scale and stretches it back (nearest neighbour)"""
    cv = np.zeros((H, W, 3), np.uint8); mk = np.zeros((H, W), bool)
    for o in objs:
        pens = block_pens(o, tiles)
        if shrink and shrink != (1.0, 1.0):
            rs = S.resample(pens, shrink[0], shrink[1]); h, w = pens.shape; sh, sw = rs.shape
            yy = np.minimum((np.arange(h) * sh // h), sh - 1); xx = np.minimum((np.arange(w) * sw // w), sw - 1)
            pens = rs[yy][:, xx]
        rgb, m = colorize(pens, pal, o["pal"]); x, y = place(o, ox, oy)
        draw(cv, mk, rgb, m, x - 0, y - 0) if False else draw(cv, mk, rgb, m, x, y)
    return cv, mk

def calibrate(objs, tiles, pal, still):
    """search the screen offset (ox, oy) that makes the drawn objects match the still best (pixels where the object layer is opaque)"""
    best = None
    for ox in range(-70, -58):
        for oy in range(-24, -8):
            cv, mk = render(objs, tiles, pal, ox, oy)
            n = mk.sum()
            if n < 200: continue
            sc = (np.abs(cv.astype(int) - still.astype(int)).sum(2)[mk] < 24).mean()
            if best is None or sc > best[0]: best = (sc, ox, oy, int(n))
    return best
