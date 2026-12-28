#!/usr/bin/env python3
"""fit lane (2026-11-16): shrink the art of one fighter and measure it. Every frame record of the fighter (all animations, tools/gfx/fit_anim.py) is composited from its blocks (fit_frame.py), resampled by (sx, sy)
in the index domain (each output pixel takes the pen with the largest covered area among the non-transparent pens; transparent when the covered area is under half), cut into 16x16 tiles on a grid anchored at the frame
origin, empty tiles dropped, identical tiles of the character shared, and the tile set is sized with the MVT2 encoder (fit_mvt2.py). sx = sy = 1 uses the same recut and is the baseline of the method:
a drawn frame is then a list of 16x16 sprites at the new grid, which loses the block sharing between frames that the original tile files have (measured, not assumed).
usage: fit_scale.py CI SX SY [CI SX SY ...]  -> prints tiles and MVT2 pages; env AW_PROG AW_TILES CODEC_WORK"""
import os, sys, pickle, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import artwalk as A, fit_frame as F, fit_mvt2 as M

def resample(cv, sx, sy):
    h, w = cv.shape
    oh, ow = max(1, int(round(h * sy))), max(1, int(round(w * sx)))
    if sx == 1.0 and sy == 1.0: return cv
    # area weights: box filter by separable cumulative sums over the pen masks
    ys = np.linspace(0, h, oh + 1); xs = np.linspace(0, w, ow + 1)
    def boxw(n, edges):
        W = np.zeros((len(edges) - 1, n), np.float32)
        for i in range(len(edges) - 1):
            a, b = edges[i], edges[i + 1]
            for j in range(int(np.floor(a)), min(n, int(np.ceil(b)))):
                W[i, j] = max(0.0, min(b, j + 1) - max(a, j))
        return W
    Wy, Wx = boxw(h, ys), boxw(w, xs)
    area = (ys[1] - ys[0]) * (xs[1] - xs[0])
    best = np.zeros((oh, ow), np.float32); pen = np.zeros((oh, ow), np.uint8); tot = np.zeros((oh, ow), np.float32)
    for p in range(1, 16):
        m = (cv == p).astype(np.float32)
        if not m.any(): continue
        r = Wy @ m @ Wx.T
        tot += r
        upd = r > best; best = np.where(upd, r, best); pen = np.where(upd, p, pen).astype(np.uint8)
    pen[tot < 0.5 * area] = 0
    return pen

def recut(cv, x0, y0, sx, sy):
    gx0 = int(np.floor(x0 * sx / 16.0)) * 16; gy0 = int(np.floor(y0 * sy / 16.0)) * 16
    ox = int(round(x0 * sx)) - gx0; oy = int(round(y0 * sy)) - gy0
    h, w = cv.shape
    H = (oy + h + 15) // 16 * 16; Wd = (ox + w + 15) // 16 * 16
    can = np.zeros((H, Wd), np.uint8); can[oy:oy + h, ox:ox + w] = cv
    out = []
    for ty in range(0, H, 16):
        for tx in range(0, Wd, 16):
            t = can[ty:ty + 16, tx:tx + 16]
            if t.any(): out.append(t)
    return out

def pack_tile(px):
    b = (px[:, 0::2] << 4) | px[:, 1::2]
    return bytes(b.astype(np.uint8).reshape(-1))

def blocks_of(rom, frames, bank):
    """unique blocks (code16 | bank, nx, ny) over the frames: the units the art is shared in"""
    bs = set()
    for fp in frames:
        for c, a, x, y in F.frame_blocks(rom, fp):
            bs.add((c | bank, ((a >> 8) & 15) + 1, ((a >> 12) & 15) + 1))
    return sorted(bs)

def run_blocks(ci, sx, sy, rom, tiles, frames, extra_tiles=()):
    """block mode: each unique block is resampled on its own (sharing between frames kept) and stored as a texture padded to 16x16 tiles from its top left corner"""
    bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16
    uniq = {}; nref = 0
    for code, nx, ny in blocks_of(rom, frames, bank):
        cv = np.zeros((16 * ny, 16 * nx), np.uint8)
        for ty in range(ny):
            for tx in range(nx):
                t = (code & ~15) + ((code + tx) & 15) + 16 * ty
                if t < len(tiles): cv[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16] = F.tile_pixels(bytes(np.asarray(tiles[t])))
        if not cv.any(): continue
        rs = resample(cv, sx, sy)
        H = (rs.shape[0] + 15) // 16 * 16; W = (rs.shape[1] + 15) // 16 * 16
        can = np.zeros((H, W), np.uint8); can[:rs.shape[0], :rs.shape[1]] = rs
        for ty in range(0, H, 16):
            for tx in range(0, W, 16):
                t = can[ty:ty + 16, tx:tx + 16]
                if t.any(): nref += 1; uniq.setdefault(pack_tile(t), len(uniq))
    got = set()
    for code, nx, ny in blocks_of(rom, frames, bank):
        for ty in range(ny):
            for tx in range(nx): got.add((code & ~15) + ((code + tx) & 15) + 16 * ty)
    for t in extra_tiles:
        if t in got or t >= len(tiles): continue
        rs = resample(F.tile_pixels(bytes(np.asarray(tiles[t]))), sx, sy)
        if not rs.any(): continue
        H = (rs.shape[0] + 15) // 16 * 16; W = (rs.shape[1] + 15) // 16 * 16
        can = np.zeros((H, W), np.uint8); can[:rs.shape[0], :rs.shape[1]] = rs
        nref += 1; uniq.setdefault(pack_tile(can[:16, :16]), len(uniq))
    tl = list(uniq.keys())
    r = M.mvt2_size(list(range(len(tl))), tl); r["refs"] = nref; return r

def run_file(ci, sx, sy, rom, tiles, frames, extra_tiles):
    """block mode over the walk frames, plus every other tile of the file (region tiles no walked block names) as a 1x1 block, so the sized set is the whole file set"""
    r = run_blocks(ci, sx, sy, rom, tiles, frames, extra_tiles); return r

def run(ci, sx, sy, rom, tiles, frames):
    bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16
    uniq = {}; nref = 0
    for fp in frames:
        r = F.composite(rom, fp, bank, tiles)
        if r is None: continue
        cv, x0, y0 = r
        for t in recut(resample(cv, sx, sy), x0, y0, sx, sy):
            nref += 1; b = pack_tile(t)
            uniq.setdefault(b, len(uniq))
    tl = list(uniq.keys())
    r = M.mvt2_size(list(range(len(tl))), tl)          # dense codes: the index is a plain table here (sparse-gap effects of real codes are not modelled)
    r["refs"] = nref; return r

if __name__ == "__main__":
    nb = np.load(os.path.join(os.environ["CODEC_WORK"], "..", "fit", "ft", "nb.npy")) if False else None
    rom = A.Rom(os.environ["AW_PROG"]); tiles = np.load(os.environ["AW_TILES"], mmap_mode="r")
    al = pickle.load(open(os.environ["FIT_ALLAN"], "rb"))
    a = sys.argv[1:]
    for i in range(0, len(a), 3):
        ci, sx, sy = int(a[i]), float(a[i + 1]), float(a[i + 2])
        fr = sorted(set().union(*[x["frames"] for x in al[ci] if x["ok"] and not x["badframes"]]))
        r = (run_blocks if os.environ.get("FIT_MODE") == "block" else run)(ci, sx, sy, rom, tiles, fr)
        print(os.environ.get("FIT_MODE", "frame"), "ci %d scale %.2f x %.2f frames %d refs %d unique tiles %d blob %d stream %d MVT2 file %d B = %.1f pages" % (ci, sx, sy, len(fr), r["refs"], r["tiles"], r["blob_bytes"], r["stream_bytes"], r["file_bytes"], r["file_bytes"] / 4096.0), flush=True)
