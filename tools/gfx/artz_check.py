#!/usr/bin/env python3
"""artz lane (2026-11-16): coverage check of the built art files. For every selectable character and every hidden index: the non-blank tiles that the static walk (artz_cover.py) reaches must all be in the
character's file (CZnn.BIN deflate pages or THnn.BIN tile Huffman, whichever DIR holds; alternates are checked against base file plus delta). Also splits the tiles the walk adds beyond the region by evidence:
seen drawn in the observed runs (codec lane sets.json, all keys) or reached by the walk only.
usage: artz_check.py DIR [TH|CZ]     env as artz_build.py. Exit 1 when a walk tile is missing."""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artz_sets as S, artz_cover as C
import artz_read as R
DIR = sys.argv[1]; KIND = sys.argv[2] if len(sys.argv) > 2 else "TH"
G = S.load_all(); allobs = set()
for v in G["sets"]["sets"].values(): allobs |= set(v)
def codes_of(path):
    b = open(path, "rb").read()
    if b[:4] == b"MVZ2": return R.codes(R.parse(b))
    nseg, so, io = struct.unpack(">III", b[8:12] + b[20:24] + b[24:28]) if False else (struct.unpack(">I", b[8:12])[0], struct.unpack(">I", b[20:24])[0], struct.unpack(">I", b[24:28])[0])
    out = set()
    for i in range(nseg):
        lo, n, k = struct.unpack(">III", b[so + 12 * i: so + 12 * i + 12])
        for j in range(n):
            if struct.unpack(">I", b[io + 4 * (k + j): io + 4 * (k + j) + 4])[0] != 0xFFFFFFFF: out.add(lo + j)
    return out
bad = 0; files = {}
for f in S.file_sets(G, False, False):
    fn = os.path.join(DIR, "%s%02d.BIN" % (KIND, f["fid"]))
    have = codes_of(fn) if os.path.exists(fn) else set()
    files[f["ci"]] = have
    if f["kind"] == "select":
        miss = f["walk"] - have; ex = f["extra"]
        ob = len(ex & allobs)
        print("%-18s ci %2d walk %6d region %6d extra %5d (seen drawn %5d, walk only %5d) in file %6d MISSING %d" % (f["label"], f["ci"], len(f["walk"]), len(f["region"]), len(ex), ob, len(ex) - ob, len(have), len(miss)))
        bad += len(miss)
    else:
        full = have | (files.get(f["base_ci"], set()) if f["base_ci"] is not None else set()); miss = f["walk"] - full
        print("%-40s ci %2d walk %6d file %6d (+ base) MISSING %d" % (f["label"], f["ci"], len(f["walk"]), len(have), len(miss))); bad += len(miss)
print("walk tiles missing from files:", bad); sys.exit(1 if bad else 0)
