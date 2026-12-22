#!/usr/bin/env python3
"""artfit lane (2026-11-17): full size MVT5 la files for tile sets that are not one of the 15 selectable fighters: the hidden and boss character indices 0, 8, 17, the Chun-Li alternate 21 (delta over MX11),
and the common art files (a file id and a set of tile codes). Same writer as artq_full.py (art75_build.build, mode la, dictionary 256), one file per set, padded to whole 4 KB pages.
usage: artfit_mx.py OUTDIR --chars 0,8,17,21 [--check]      artfit_mx.py OUTDIR --set NAME=ID:codes.txt [--check]   (codes.txt: one hex tile code per line)
env as artq_full.py (artfit env.sh) plus ART75_SCAN. Derived game data: outputs stay outside git."""
import os, sys, argparse, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, mixed_plan as P, art75_lib as L, art75_build as B

def plan_for(fid, tiles):
    return dict(ci=fid, full=set(tiles), shrunk={}, bscale={}, scales=[(1.0, 1.0)])

def build_one(fid, tiles, outdir, name, check=False):
    E = L.setup(); E["files"][fid] = dict(E["files"].get(fid, {}), ci=fid, tiles=set(tiles))
    tiles = {t for t in tiles if t < len(E["tiles"])}   # blank (all zero) tiles stay in the file: a drawn blank tile must not read as a missing tile
    p = plan_for(fid, tiles)
    blob, r = B.build(fid, p, "la", 256)
    blob = blob + bytes(-len(blob) % 4096)
    os.makedirs(outdir, exist_ok=True); open(os.path.join(outdir, name + ".BIN"), "wb").write(blob)
    res = dict(name=name, fid=fid, tiles=len(tiles), pages=len(blob) // 4096, file_bytes=r["file_bytes"], parts=r["parts"])
    if check:
        bad, nt, nb = B.check(blob[:r["file_bytes"]], p); res["check_bad"] = bad; res["check_tiles"] = nt
    return res

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--chars", default=""); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--check", action="store_true")
    a = ap.parse_args(); E = L.setup(); outs = []
    for c in [int(x) for x in a.chars.split(",") if x]:
        ts = set(E["files"][c]["tiles"])
        if c in L.ALT: ts -= set(E["files"][L.ALT[c]]["tiles"])      # alternate: only what the base file lacks
        outs.append(build_one(c, ts, a.out, "MX%02d" % c, a.check))
    for s in a.set:
        name, rest = s.split("=", 1); fid, fn = rest.split(":", 1)
        codes = {int(l.split()[0], 16) for l in open(fn) if l.strip()}
        outs.append(build_one(int(fid), codes, a.out, name, a.check))
    for o in outs: print(json.dumps(o))
