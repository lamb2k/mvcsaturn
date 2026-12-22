#!/usr/bin/env python3
"""artq lane (2026-11-16), method A: near-lossless hrd. The hrd tile codec (docs/notes/TILE-CODEC.md) codes each half row (8 pixels, 4 bytes) as zero, same as the half above, a dictionary hit (2 bytes) or raw (4 bytes).
Here the encoder may replace a half row by a nearby one so more halves cost nothing or 2 bytes. The decoder, format and tables are unchanged (an hrd decoder reads the output as is); only the encoder is new and offline.
A substitution r for the half h is allowed when
  - opaque pixels stay opaque and transparent pixels stay transparent (the silhouette is exact),
  - at most `emax` of the 8 pixels differ,
  - every differing pixel changes by at most `dmax` in palette distance (RGB Euclid 0..441 between the two pens of the fighter's palette),
  - protected pixels are exact: silhouette edge pixels (opaque with a transparent 4 neighbour, taken on the whole block), and with protect='line' also the dark outline pixels and the near white highlight pixels (needs the fighter's palette).
Order of preference per half (decode order, "above" is the already decoded half of the tile): zero (h is zero), same as above (exact or allowed), dictionary hit (exact or allowed, least error), raw.
The dictionary is built by leader clustering: unique halves by count, each joins the first centre it may be replaced by, else becomes a centre; the 4,096 centres with the largest totals are the dictionary.
usage (module): lossy(f, emax, dmax, protect, pal) -> (modified tile pens (n,16,16), stats dict)"""
import os, sys, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import numpy as np
import artq_lib as Q, mixed_plan as P

def protect_masks(f, pal, level):
    """(n,16,16) bool of pixels that must stay exact, from the whole block context of every block that uses the tile (union)"""
    n = len(f.codes); pm = np.zeros((n, 16, 16), bool)
    for b in f.cd["blocks"]:
        cv = f.block_canvas(b); m = Q.silhouette_edge(cv)
        if level in ("dark", "line") and pal is not None:
            dk, hi = Q.line_masks(cv, pal); m |= dk
            if level == "line": m |= hi
        code, nx, ny = b
        for ty in range(ny):
            for tx in range(nx):
                i = f.row.get(P.tile_code(code, tx, ty))
                if i is not None: pm[i] |= m[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
    # tiles no block names (extras): tile local edge
    seen = set()
    for b in f.cd["blocks"]:
        for t in P.block_tiles(b): seen.add(t)
    for c, i in f.row.items():
        if c not in seen: pm[i] = Q.silhouette_edge(f.px[i])
    return pm

def unp(v):
    """u32 half (8 nibbles, left pixel in the high nibble) -> (8,) uint8; also works on arrays (k,) -> (k, 8)"""
    v = np.asarray(v, np.uint32); sh = np.array([28, 24, 20, 16, 12, 8, 4, 0], np.uint32)
    return ((v[..., None] >> sh) & 15).astype(np.uint8)

def nib_diff(a, B):
    """number of differing pixels between the u32 half a and each u32 of B"""
    x = (B ^ np.uint32(a)).astype(np.uint32); m = (x | (x >> 1) | (x >> 2) | (x >> 3)) & np.uint32(0x11111111)
    return ((m * np.uint32(0x11111111)) >> np.uint32(28)) & np.uint32(15)

class Subst:
    """allowed substitution of a half h (u32) by rows r (u32 array) given protection mask q (8 bits, bit j = pixel j protected)"""
    def __init__(self, emax, dmax, pal):
        self.emax = emax
        D = Q.pen_dist(pal) if pal is not None else np.zeros((16, 16))     # no palette: every opaque pen change counts as distance 0 (only emax bounds it)
        ok = (D <= dmax); ok[0, :] = False; ok[:, 0] = False; ok[0, 0] = True; self.ok = ok.reshape(-1)
    def near(self, h, R, q, lo=0):
        """indices (into R) of rows that may replace h, with their pixel error"""
        cnt = nib_diff(h, R)
        idx = np.nonzero(cnt <= self.emax)[0]
        if len(idx) == 0: return idx, cnt[idx]
        hn = unp(h); cn = unp(R[idx]); diff = cn != hn
        qm = ((q >> np.arange(7, -1, -1)) & 1).astype(bool)
        bad = (diff & (qm | ~self.ok[hn.astype(np.int32) * 16 + cn])).any(1)
        return idx[~bad], cnt[idx][~bad]

def lossy(f, emax, dmax, protect="sil", pal=None, N=4096, cap_centres=24000, verbose=False):
    """f = Fighter: lossy halves over the fighter's own tile set (full resolution)"""
    n = len(f.codes)
    pm = protect_masks(f, pal, protect) if protect != "none" else np.zeros((n, 16, 16), bool)
    return lossy_px(f.px, pm, emax, dmax, pal, N, cap_centres, protect)

def lossy_px(px0, pm, emax, dmax, pal=None, N=4096, cap_centres=24000, protect="sil"):
    """core on a pen array (n,16,16) and a protection mask (n,16,16): -> (modified pens, stats)"""
    n = len(px0); S = Subst(emax, dmax, pal)
    H = np.frombuffer(b"".join(Q.pack(px0)), ">u4").astype(np.uint32).reshape(n, 32)
    Qm = np.packbits(pm.reshape(n, 16, 2, 8).reshape(n, 32, 8), axis=2).reshape(n, 32).astype(np.int64)
    cnt = collections.Counter()
    for t in range(n):
        row = H[t].tolist()
        for i, v in enumerate(row):
            if v and not (i >= 2 and v == row[i - 2]): cnt[v] += 1
    uniq = [k for k, _ in cnt.most_common()]
    cent = np.zeros(cap_centres, np.uint32); nc = 0; tot = []
    for v in uniq:
        if nc:
            idx, er = S.near(v, cent[:nc], 0)
            if len(idx):
                j = int(idx[np.argmin(er)]); tot[j] += cnt[v]; continue
        if nc < cap_centres: cent[nc] = v; tot.append(cnt[v]); nc += 1
    order = np.argsort(-np.array(tot), kind="stable")
    keep = [j for j in order[:N] if tot[j] >= 3]
    D = cent[keep].astype(np.uint32); dk = set(int(x) for x in D)
    out = H.copy(); cache = {}; tags = np.zeros((n, 4), np.int32)
    for t in range(n):
        for i in range(32):
            v = int(H[t, i])
            if v == 0: tags[t, 0] += 1; continue
            q = int(Qm[t, i])
            if i >= 2:
                a = int(out[t, i - 2])
                if a == v: tags[t, 1] += 1; continue
                if a:
                    kk = (v, q, a); c = cache.get(kk)
                    if c is None: c = len(S.near(v, np.array([a], np.uint32), q)[0]) > 0; cache[kk] = c
                    if c: out[t, i] = a; tags[t, 1] += 1; continue
            if v in dk: tags[t, 2] += 1; continue
            kk = (v, q); c = cache.get(kk)
            if c is None:
                idx, er = S.near(v, D, q); c = int(D[idx[np.argmin(er)]]) if len(idx) else -1; cache[kk] = c
            if c >= 0: out[t, i] = c; tags[t, 2] += 1
            else: tags[t, 3] += 1
    px = unp(out.reshape(-1)).reshape(n, 32, 8).reshape(n, 16, 2, 8).reshape(n, 16, 16)
    cyc = [Q.hrd_cycles(*r) for r in tags]
    st = dict(emax=emax, dmax=dmax, protect=protect, centres=nc, dict_entries=len(keep), pixels_changed=int((px != px0).sum()), pixels=int((px0 != 0).sum()),
              tags=tags.sum(0).tolist(), cycles_mean=float(np.mean(cyc)), cycles_p95=float(np.percentile(cyc, 95)))
    return px, st

if __name__ == "__main__":
    import time
    ci = int(sys.argv[1]); emax = int(sys.argv[2]); dmax = float(sys.argv[3]); prot = sys.argv[4] if len(sys.argv) > 4 else "sil"
    f = Q.Fighter(ci); pal = Q.load_palettes().get(ci); t = time.time()
    px, st = lossy(f, emax, dmax, prot, pal); r = f.size(Q.pack(px)); print(st, "pages %.1f vs %.1f" % (r["pages_f"], f.size()["pages_f"]), round(time.time() - t), "s")
