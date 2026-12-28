#!/usr/bin/env python3
"""artz lane (2026-11-16): which tiles go into which character file. Shared by artz_build.py (deflate pages, MVZ2) and artz_thuff.py (tile Huffman, MVT2).
file_sets(lean, standalone) -> list of dict(fid, label, ci, tiles=set, region=set|None, walk=set, kind='select'|'hidden', base_ci)
Selectable character: every non-blank tile of its region (as char_sets.py) UNION every non-blank tile the static walk reaches from its character index (tools/gfx/artz_cover.py).
Hidden and alternate indices (artz_cover.HIDDEN) get a file of their own; an alternate holds only the tiles its selectable base file lacks (standalone=True makes it whole).
lean=True drops walk tiles that the resident common art or another character's region already hold."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import artz_cover as C

def load_all():
    nb, sets, rom = C.load()
    tiles = np.load(os.environ["AW_TILES"], mmap_mode="r")
    regs = {k: tuple(v) for k, v in sets["regions"].items() if k not in ("pool", "rare")}
    names = list(sets["regions"].keys())
    ws, bank = C.walk_sets(rom, nb)
    cen = os.environ["AW_ARTCENSUS"]; resident = set()   # the gfx 3 art census folder (census_*.txt)
    for f in ("census_dumps", "census_dumps_ui", "census_found", "census_m1pw", "census_stills"):
        p = cen + "/" + f + ".txt"
        if os.path.exists(p):
            for l in open(p):
                if l.split():
                    c = int(l.split()[0], 16)
                    if c < len(nb) and nb[c] and not any(lo <= c <= hi for lo, hi in regs.values()): resident.add(c)
    return dict(nb=nb, sets=sets, tiles=tiles, regs=regs, names=names, ws=ws, resident=resident)

def region_set(G, name):
    lo, hi = G["regs"][name]; return {c for c in range(lo, hi + 1) if G["nb"][c]}

def other_region(G, x, name):
    return any(lo <= x <= hi for k, (lo, hi) in G["regs"].items() if k != name)

def file_sets(G, lean=False, standalone=False):
    out = []; base = {}
    for ci, name in sorted(C.SELECT.items(), key=lambda kv: G["names"].index(kv[1])):
        reg = region_set(G, name); walk = G["ws"][ci]; extra = walk - reg
        drop = {x for x in extra if x in G["resident"] or other_region(G, x, name)}
        base[ci] = reg | extra
        out.append(dict(fid=G["names"].index(name), label=name, ci=ci, tiles=reg | (extra - drop if lean else extra), region=reg, walk=walk, extra=extra,
                        extra_resident=len(extra & G["resident"]), extra_other_region=len({x for x in extra if other_region(G, x, name)}), kind="select", base_ci=None))
    fid = len(G["names"])
    for ci, bci in C.HIDDEN.items():
        t = set(G["ws"][ci])
        if bci is not None and not standalone: t -= base[bci]
        out.append(dict(fid=fid, label=C.HIDDEN_NAME[ci] + (" (delta over its base file)" if bci is not None and not standalone else ""), ci=ci, tiles=t, region=None, walk=G["ws"][ci],
                        extra=None, kind="hidden", base_ci=bci)); fid += 1
    return out
