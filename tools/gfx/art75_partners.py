#!/usr/bin/env python3
"""art75 lane (2026-11-16): special partner (assist) art at full and at 75 x 75 percent, per partner cluster, real encoder.
Partner frames = structurally valid frame records (aw_scan_frames.py scan_frames.pkl) with 60 percent or more of their tiles in the observed rare set (sets.json 'rare'), as aw_table_partners.py. Partners are the clusters of those tiles (gap 512 codes).
Per cluster: tiles (static, all non blank tiles of its frames), blocks (code, nx, ny); sizes in 4 KB pages (stream bytes + 4 B x tiles index, one file per partner): full tiles (MVT2 style, bit packed, one dictionary of 4,096 halves)
versus blocks at 75 x 75 (block mode of mixed_plan.shrunk_image, MVT5 style stream and index, one dictionary of 256). usage: art75_partners.py OUT.json   env as mixed_plan.py plus ART75_SCAN"""
import os, sys, json, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import mixed_plan as P, art75_lib as L, art75_build as B, artwalk as A, fit_mvt2 as M, codec

def clusters(s, gap=512):
    out = []
    for x in sorted(s):
        if out and x - out[-1][1] <= gap: out[-1][1] = x
        else: out.append([x, x])
    return out

def main(outp):
    E = L.setup(); G = L._g["G"]; nb = G["nb"]; tiles = E["tiles"]; rom = E["rom"]
    sets = json.load(open(os.environ["AW_SETS"])); rare = set(sets["sets"]["rare"])
    frames = []                                    # (tiles, blocks)
    for a, fi in L._g["scan"]:
        ents = fi[1]
        if not ents: continue
        for b in range(4):
            t = set(); bl = []
            for c, at in ents:
                nx = ((at >> 8) & 15) + 1; ny = ((at >> 12) & 15) + 1; blk = (c | (b << 16), nx, ny); bl.append(blk)
                for x in P.block_tiles(blk):
                    if x < len(nb) and nb[x]: t.add(x)
            if t and len(t & rare) >= 0.6 * len(t): frames.append((t, bl)); break
    tl = set().union(*[f[0] for f in frames]); cl = clusters(tl)
    res = []; sx, sy = P.RULES["scale"]
    for lo, hi in cl:
        fs = [f for f in frames if all(lo <= x <= hi for x in f[0])]
        t = set().union(*[f[0] for f in fs]) if fs else set()
        if len(t) < 50: continue
        blocks = {b for f in fs for b in f[1] if any(lo <= x <= hi and x < len(nb) and nb[x] for x in P.block_tiles(b))}
        # full: tiles as stored today
        codes = sorted(t); full = M.mvt2_size(codes, [bytes(np.asarray(tiles[c])) for c in codes])
        # shrunk: blocks at 75 x 75, plus tiles of the cluster no scanned block names stay full
        shr = {b: P.shrunk_image(0, b, sx, sy) for b in sorted(blocks)}
        named = {x for b in blocks for x in P.block_tiles(b)}
        p = dict(ci=0, full=t - named, shrunk=shr, bscale={b: 0 for b in shr}, scales=[(sx, sy)])
        blob, r = B.build(0, p, "la", 256)
        res.append(dict(lo=lo, hi=hi, frames=len(fs), tiles=len(t), blocks=len(blocks), full_pages=round(full["file_bytes"] / 4096, 2), full_stream_KB=round(full["stream_bytes"] / 1024, 1),
                        t5_pages=round(r["file_bytes"] / 4096, 2), t5_stream_KB=round(r["parts"]["stream"] / 1024, 1), t5_head_pages=round((r["file_bytes"] - r["parts"]["stream"]) / 4096, 2)))
        print(res[-1], flush=True)
    json.dump(res, open(outp, "w"), indent=1)
    f = sum(r["full_pages"] for r in res); s = sum(r["t5_pages"] for r in res)
    print("partners %d  full %.1f pages  T5 %.1f pages  ratio %.3f  per partner %.1f -> %.1f" % (len(res), f, s, s / f, f / len(res), s / len(res)))

if __name__ == "__main__": main(sys.argv[1])
