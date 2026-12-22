#!/usr/bin/env python3
"""artq lane (2026-11-16), method B: VDP1 aware shrink. Stored art is each block resampled to s x s of its size (same file layout as the mixed lane's MVT3 shrunk blocks, docs/notes/MIXED.md section 6):
a stored 16x16 tile i is drawn by one scaled sprite whose destination spans [e_i, e_i+1) along the block, nearest neighbour texels, so a stored texel covers one or two destination pixels along each axis, fixed by the edges.
Plain (the fit and mixed lanes): every output pixel takes the pen with the largest covered area (fit_scale.resample), which does not know which texel the hardware repeats.
Selected (here): the destination pixels each stored texel covers are known exactly (`axis_map`), so each stored texel takes the pen with the least weighted distance to the pens it will have to stand for.
  weight of a source pixel: 1, times `wedge` on silhouette edge pixels, `wline` on dark outline pixels, `whi` on near white highlight pixels (the last two need the fighter's palette);
  distance between pens: palette RGB distance (transparent to opaque: `tdist`), or 100 for any change when the fighter has no palette.
Phase: the destination edges of tiles 1.. are round((16 i + off) / s) with off in `offs` (per axis, chosen per block by least weighted error: a nibble in the block table entry, see ARTQ.md); off 0 is the mixed lane's rule.
Everything here is HOST: the draw is the host reference of the sprite path (nearest neighbour from the edges above), not a Saturn or VDP1 run."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import artq_lib as Q, mixed_plan as P, fit_scale as FS

def edges(Wd, s, off=0):
    """destination edges of the stored tiles along one axis of a block Wd pixels long: (mx + 1) values, edge 0 = 0, last >= Wd"""
    mx = (int(round(Wd * s)) + 15) // 16
    e = [0] + [int(round((16.0 * i + off) / s)) for i in range(1, mx + 1)]
    return mx, e

def axis_map(Wd, s, off=0, flip=False):
    """for each destination pixel of the block: the stored texel along the axis (16 * tile + column), as the sprite path draws it; the mixed lane's rule at off = 0"""
    mx, e = edges(Wd, s, off); src = np.full(Wd, -1, np.int32)
    for i in range(mx):
        w = e[i + 1] - e[i]
        for p in range(e[i], min(e[i + 1], Wd)):
            t = ((p - e[i]) * 16) // w; d = Wd - 1 - p if flip else p
            if 0 <= d < Wd: src[d] = 16 * i + t
    return mx, src

class Weights:
    def __init__(self, pal, wedge=3.0, wline=3.0, whi=2.0, tdist=255.0):
        self.pal = pal; self.wedge, self.wline, self.whi = wedge, wline, whi
        if pal is not None:
            D = Q.pen_dist(pal); D[0, 1:] = D[1:, 0] = tdist; self.D = D
        else:
            D = 100.0 * (1 - np.eye(16)); D[0, 1:] = D[1:, 0] = tdist; self.D = D
    def weight(self, cv):
        w = np.ones(cv.shape, np.float32); w[Q.silhouette_edge(cv)] *= self.wedge
        if self.pal is not None:
            dk, hi = Q.line_masks(cv, self.pal); w[dk] *= self.wline; w[hi] *= self.whi
        w[cv == 0] = 1.0
        return w

def plain_texture(cv, s, phx=0, phy=0):
    """the mixed lane's resample (area vote), as stored: -> (mx, my, tex (16 my, 16 mx))"""
    Hd, Wd = cv.shape; rs = FS.resample(cv, s[0], s[1])
    Hh = (rs.shape[0] + 15) // 16 * 16; Ww = (rs.shape[1] + 15) // 16 * 16
    tex = np.zeros((Hh, Ww), np.uint8); tex[:rs.shape[0], :rs.shape[1]] = rs
    return Ww // 16, Hh // 16, tex

def select_texture(cv, s, W, offs=(0,), tied=False):
    """best stored texture of the block image cv for the given scale (sx, sy) and weights W; tries every (offx, offy) in offs x offs. -> (mx, my, tex, (offx, offy), weighted error)"""
    Hd, Wd = cv.shape; wt = W.weight(cv); best = None
    # per pen weighted indicator images
    ind = [(wt * (cv == p)).astype(np.float32) for p in range(16)]
    for ox in offs:
        mx, mapx = axis_map(Wd, s[0], ox)
        Ax = np.zeros((16 * mx, Wd), np.float32); ok = mapx >= 0; Ax[mapx[ok], np.nonzero(ok)[0]] = 1
        for oy in offs:
            my, mapy = axis_map(Hd, s[1], oy)
            Ay = np.zeros((16 * my, Hd), np.float32); ok = mapy >= 0; Ay[mapy[ok], np.nonzero(ok)[0]] = 1
            hist = np.stack([Ay @ ind[p] @ Ax.T for p in range(16)], 0)          # (16 pens, 16 my, 16 mx): weighted count of source pens each texel stands for
            cost = np.einsum("kp,pyx->kyx", W.D.astype(np.float32), hist)         # cost of storing pen k in the texel
            tex = cost.argmin(0).astype(np.uint8); covered = hist.sum(0) > 0; tex[~covered] = 0
            err = float(np.take_along_axis(cost, tex[None].astype(np.int64), 0)[0].sum())
            if best is None or err < best[4]: best = (mx, my, tex, (ox, oy), err)
    return best

def stored_tiles(tex, mx, my):
    out = []
    for ty in range(my):
        for tx in range(mx):
            t = tex[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
            out.append(FS.pack_tile(t) if t.any() else None)
    return out

def reconstruct(tex, Wd, Hd, s, off=(0, 0), flip=(0, 0)):
    """the block as drawn from its stored texture (host reference of the sprite path), (Hd, Wd) pens"""
    _, mapx = axis_map(Wd, s[0], off[0], flip[0]); _, mapy = axis_map(Hd, s[1], off[1], flip[1])
    ok_x = mapx >= 0; ok_y = mapy >= 0
    sub = tex[np.ix_(np.where(ok_y, mapy, 0), np.where(ok_x, mapx, 0))].copy(); sub[~ok_y, :] = 0; sub[:, ~ok_x] = 0
    return sub

class Shrunk:
    """all blocks of a fighter shrunk by one method; stored texture per block + the plan dict for sizing"""
    def __init__(self, f, s, method="plain", pal=None, offs=(0,), weights=None):
        self.f = f; self.s = s; self.method = method; self.pal = pal; self.tex = {}; self.off = {}
        W = weights or Weights(pal)
        for b in sorted(f.cd["blocks"]):
            cv = f.block_canvas(b)
            if not cv.any():
                mx, my = edges(cv.shape[1], s[0])[0], edges(cv.shape[0], s[1])[0]; self.tex[b] = (mx, my, np.zeros((16 * my, 16 * mx), np.uint8)); self.off[b] = (0, 0); continue
            if method == "plain": mx, my, tex = plain_texture(cv, s); off = (0, 0)
            else: mx, my, tex, off, _ = select_texture(cv, s, W, offs)
            self.tex[b] = (mx, my, tex); self.off[b] = off
    def plan(self):
        """mixed_plan plan dict of the all-shrunk tier T5 with these textures: the unreferenced file tiles stay full"""
        p = P.plan(self.f.ci, dict(P.RULES["tiers"]["T5_all75"]))
        p["shrunk"] = {b: (mx, my, stored_tiles(tex, mx, my)) for b, (mx, my, tex) in self.tex.items() if True}
        p["bscale"] = {b: 0 for b in p["shrunk"]}
        return p
    def size(self):
        return P.size(self.plan())
    def canvas_of(self, b):
        if b not in self.tex: return self.f.block_canvas(b)
        mx, my, tex = self.tex[b]; code, nx, ny = b
        return reconstruct(tex, 16 * nx, 16 * ny, self.s, self.off[b])

def lossy_stored(sh, emax, dmax, protect="sil", N=4096):
    """method C: near lossless half rows (artq_lossy) over the stored tiles of a Shrunk set (shrunk textures and the unreferenced full tiles). Replaces sh.tex by the modified textures.
    -> (pages_f, stats). Protection masks come from the stored textures themselves (their silhouette, outline and highlight pixels)."""
    import artq_lossy as AL, fit_mvt2 as M
    p = sh.plan(); codes, tb, flags, btab = P.layout(p); px = Q.pix(tb); n = len(codes); pm = np.zeros((n, 16, 16), bool); idx = {c: i for i, c in enumerate(codes)}
    for b, mx, my, slots in btab:
        tex = sh.tex[b][2]; m = Q.silhouette_edge(tex)
        if protect in ("dark", "line") and sh.pal is not None:
            dk, hi = Q.line_masks(tex, sh.pal); m = m | dk
            if protect == "line": m = m | hi
        for k, vc in enumerate(slots):
            ty, tx = divmod(k, mx); pm[idx[vc]] = m[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
    for i, fl in enumerate(flags):
        if fl == 0: pm[i] = Q.silhouette_edge(px[i])
    if protect == "none": pm[:] = False
    px2, st = AL.lossy_px(px, pm, emax, dmax, sh.pal, N, protect=protect)
    for b, mx, my, slots in btab:
        tex = np.zeros((16 * my, 16 * mx), np.uint8)
        for k, vc in enumerate(slots):
            ty, tx = divmod(k, mx); tex[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16] = px2[idx[vc]]
        sh.tex[b] = (mx, my, tex)
    r = Q.size_n(codes, Q.pack(px2), N); bt = sum(6 for _ in btab)
    return (r["file_bytes"] + bt) / 4096.0, st
