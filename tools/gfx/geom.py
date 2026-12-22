#!/usr/bin/env python3
"""Sprite geometry proof (lane gfx, MAME). For one captured frame (tools/gfx/cap.lua: full still, both object RAM banks, palette) find the shift that
puts our rendering of the object list on the MAME picture. Every visible sprite pixel is drawn from the real graphics region with the dumped palette,
in list order (first entry drawn first, so later entries on top, and the reverse, both tried); the score is the share of sprite pixels whose colour
equals the MAME pixel at the shifted place. Free parameters: shift (bx, by) from the raw 10 bit object x, y to the 384 x 224 MAME picture, and a second
shift for objects with attribute bit 7 (the "relative" flag of kit/tools/cps2_objects.py). Output: a table per frame, no game data.
usage: geom.py CAPDIR FRAME [FRAME ...]     env: GFX_TILES (tiles.npy from tools/codec/realtiles.py, Saturn form)"""
import os, sys, struct
import numpy as np
from PIL import Image

TILES = np.load(os.environ["GFX_TILES"], mmap_mode="r")


def objects(raw):
    out = []
    for i in range(0x400):
        xw, yw, cw, aw = struct.unpack_from(">4H", raw, i * 8)
        if yw >= 0x8000 or aw >= 0xFF00:
            break
        out.append((xw, yw, cw + ((yw & 0x6000) << 3), aw))
    return out


def tile_pixels(code, fx, fy):
    t = np.asarray(TILES[code % len(TILES)])
    p = np.empty(256, np.uint8)
    p[0::2] = t >> 4
    p[1::2] = t & 15
    p = p.reshape(16, 16)
    if fx: p = p[:, ::-1]
    if fy: p = p[::-1, :]
    return p


def sprite_pixels(objs, pal, reverse=False):
    """-> dict (X, Y) -> (colour, flagged) of every opaque sprite pixel at raw object coordinates (before any bias); a later drawn pixel replaces an earlier one (painter)."""
    col = np.zeros((1024, 1024), np.uint32); flg = np.zeros((1024, 1024), np.uint8); msk = np.zeros((1024, 1024), bool)
    seq = list(reversed(objs)) if reverse else objs
    for xw, yw, code, aw in seq:
        nx, ny = ((aw >> 8) & 15) + 1, ((aw >> 12) & 15) + 1
        fx, fy = (aw >> 5) & 1, (aw >> 6) & 1
        bank = aw & 31
        flagged = (aw >> 7) & 1
        for ty in range(ny):
            for tx in range(nx):
                if fx or fy:
                    t = code + (nx - 1 - tx if fx else tx) + 0x10 * (ny - 1 - ty if fy else ty)
                else:
                    t = (code & ~0xF) + ((code + tx) & 0xF) + 0x10 * ty
                px = tile_pixels(t, fx, fy)
                nz = px > 0
                if not nz.any():
                    continue
                ys = (yw + ty * 16 + np.arange(16)) & 0x3FF
                xs = (xw + tx * 16 + np.arange(16)) & 0x3FF
                sub = np.ix_(ys, xs)
                c = pal[bank * 16 + np.maximum(px.astype(np.int32), 1) - 1]
                cc, ff, mm = col[sub], flg[sub], msk[sub]
                cc[nz] = c[nz]; ff[nz] = flagged; mm |= nz
                col[sub], flg[sub], msk[sub] = cc, ff, mm
    ys, xs = np.nonzero(msk)
    return {(int(x), int(y)): (int(col[y, x]), int(flg[y, x])) for y, x in zip(ys, xs)}


def search(canvas, shot, rng_x, rng_y, flagged_sel):
    pts = [(X, Y, c) for (X, Y), (c, f) in canvas.items() if f == flagged_sel]
    if not pts:
        return None
    X = np.array([p[0] for p in pts]); Y = np.array([p[1] for p in pts]); C = np.array([p[2] for p in pts])
    H, W = shot.shape
    best = []
    for by in rng_y:
        sy = (Y + by) & 0x3FF
        oky = sy < H
        for bx in rng_x:
            sx = (X + bx) & 0x3FF
            ok = oky & (sx < W)
            if ok.sum() < 20:
                continue
            m = (shot[sy[ok], sx[ok]] == C[ok]).sum()
            best.append((m / len(pts), int(ok.sum()), bx, by, len(pts)))
    best.sort(reverse=True)
    return best[:3]


def main():
    d = sys.argv[1]
    for fr in sys.argv[2:]:
        fr = int(fr)
        palb = np.fromfile(f"{d}/pal_{fr:05d}.bin", np.uint8).reshape(-1, 3).astype(np.uint32)
        pal = (palb[:, 0] << 16) | (palb[:, 1] << 8) | palb[:, 2]
        img = np.asarray(Image.open(f"{d}/snap/full_{fr:05d}.png").convert("RGB")).astype(np.uint32)
        shot = (img[..., 0] << 16) | (img[..., 1] << 8) | img[..., 2]
        for bank in ((1, 2) if os.environ.get("GEOM_FULL") else (1,)):
            objs = objects(open(f"{d}/obj{bank}_{fr:05d}.bin", "rb").read())
            for rev in ((False, True) if os.environ.get("GEOM_FULL") else (False,)):
                canvas = sprite_pixels(objs, pal, rev)
                for fl in (0, 1):
                    r = search(canvas, shot, range(-200, 200), range(-100, 100), fl)
                    n = sum(1 for v in canvas.values() if v[1] == fl)
                    print(f"frame {fr} bank {bank} {'reverse' if rev else 'forward'} flagged={fl} objects={len(objs)} pixels={n} best={r}", flush=True)


main()
