#!/usr/bin/env python3
"""fit2 lane (2026-11-17): convert MVT5 art files (MXnn.BIN of the pack folder) to MVT6, so that mvt5.c and mvt5_sh2.S can leave the build (docs/notes/RUNTIME.md section 52).
The tiles are read back out of the MVT5 file with the reference reader (art75_build.read), so the result is lossless by construction and is checked tile by tile against the source file.
usage: mvt5_to6.py SRC_PACKS OUT_DIR [--only MX30,MX31,..] [--ks 4,8,16,32]
For each file the smallest result over the cluster counts K in --ks (the assembly decoder is built for W1 = 6, WR = 5, WD = 6, so those stay fixed) is written, padded to whole 4 KB pages.
Output is derived game data: keep it outside git."""
import os, sys, struct, argparse, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art75_build as A, mvt6_build as B

def segs_of(blob):
    nseg = struct.unpack_from(">I", blob, 8)[0]; seg_off = struct.unpack_from(">I", blob, 20)[0]
    return [struct.unpack_from(">III", blob, seg_off + 12 * i) for i in range(nseg)]

MAXSEG = 96   # the RAM block of mvt6.h holds at most 96 segments (12 bytes each)

def bridge(segs, maxseg=MAXSEG):
    """merge the smallest gaps between segments (codes of the gap become blank slots, one length byte each) until at most maxseg segments are left; returns the list of (lo, n) and the slots added"""
    s = [(lo, n) for lo, n, k in segs]
    if len(s) <= maxseg: return s, 0
    gaps = sorted((s[i + 1][0] - (s[i][0] + s[i][1]), i) for i in range(len(s) - 1))[:len(s) - maxseg]
    cut = set(i for g, i in gaps); out = []; add = sum(g for g, i in gaps)
    for i, (lo, n) in enumerate(s):
        if out and (i - 1) in cut: out[-1] = (out[-1][0], lo + n - out[-1][0])
        else: out.append((lo, n))
    return out, add

def tiles_of(blob):
    """-> codes, tiles (None for a blank slot), fill = set of code indices that are bridging fillers: codes the source file does not hold (absent, not blank), which must stay absent so the loader asks the next file (length byte 1)"""
    tile = A.read(blob)[0]; codes = []; tiles = []; fill = set(); segs, add = bridge(segs_of(blob)); src = [(lo, n) for lo, n, k in segs_of(blob)]
    def inside(c): return any(lo <= c < lo + n for lo, n in src)
    for lo, n in segs:
        for c in range(lo, lo + n):
            t = tile(c)
            if not inside(c): fill.add(len(codes))
            codes.append(c); tiles.append(None if t is None else bytes(t))
    return codes, tiles, fill

def with_fill(E, codes, tiles, fill):
    """rebuild the stream and entries with a 1 byte entry (length byte 1 = absent) for every filler slot, in code order"""
    if not fill: return E
    old = E["stream"]; ent = E["ent"]; ns = bytearray(); ne = {}
    for i in range(len(codes)):
        if i in fill: ne[i] = (len(ns), 1); ns += bytes(1)
        elif i in ent: o, l = ent[i]; ne[i] = (len(ns), l); ns += old[o:o + l]
    E = dict(E); E["ent"] = ne; E["stream"] = bytes(ns) + bytes(8); return E

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--only", default=""); ap.add_argument("--ks", default="4,8,16,32")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); only = [x for x in a.only.split(",") if x]; rep = {}
    for fn in sorted(os.listdir(a.src)):
        if not (fn.startswith("MX") and fn.endswith(".BIN")) or (only and fn[:-4] not in only): continue
        blob = open(os.path.join(a.src, fn), "rb").read()
        if blob[:4] == b"MVT6": continue
        codes, tiles, fill = tiles_of(blob); fid = struct.unpack_from(">I", blob, 4)[0]; best = None
        for K in [int(x) for x in a.ks.split(",")]:
            E = with_fill(B.encode_file(tiles, dict(K=K, W1=6, lmax=12, WR=5, WD=6)), codes, tiles, fill); out, info = B.serialize(fid, codes, tiles, E)
            out = out + bytes(-len(out) % 4096)
            if best is None or len(out) < len(best[0]): best = (out, K, info)
        out, K, info = best; bad = B.check(out, tiles, codes)  # fillers read back as absent (None) like blank, the C reader tells them apart; assert not bad, (fn, bad)
        open(os.path.join(a.out, fn), "wb").write(out)
        rep[fn] = dict(K=K, src_pages=len(blob) // 4096, pages=len(out) // 4096, tiles=info["tiles"])
        print("%s K=%d tiles %d  MVT5 %d pages -> MVT6 %d pages  check OK" % (fn, K, info["tiles"], len(blob) // 4096, len(out) // 4096), flush=True)
    json.dump(rep, open(os.path.join(a.out, "convert.json"), "w"), indent=1)
