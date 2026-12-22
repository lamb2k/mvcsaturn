#!/usr/bin/env python3
"""arttier lane (HOST): per character, per animation category tile sets and hrd KB, from the static walk (artwalk.py).
Env: AW_PROG, AW_TILES, AW_SETS (as the artwalk tools), AT_HOST (folder with hrd_blob_sizes.pkl).  Output: AT_HOST/cats.pkl
cats[ci] = dict(name, reg (set of region tiles), cat_tiles {cat: set}, kb(set) via blob sizes, framecat)  plus anim level sets: anim_tiles {(cat, anim): set}"""
import sys, os, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, artwalk as A
H = os.environ["AT_HOST"]
nb, sets = A.load_gfx(os.environ["AW_TILES"], os.environ["AW_SETS"])
regs = {k: tuple(v) for k, v in sets["regions"].items() if k not in ("pool", "rare")}
bl = pickle.load(open(os.path.join(H, "hrd_blob_sizes.pkl"), "rb"))
rom = A.Rom(os.environ["AW_PROG"])
bank = [rom.w(0xe5580 + 2 * i) // 2 for i in range(23)]
IDX = {1: "War-Machine", 2: "Captain-America", 3: "Hulk", 4: "Wolverine", 5: "Gambit", 6: "Venom", 7: "Spider-Man", 16: "Mega-Man", 9: "Ryu", 10: "Captain-Commando",
       11: "Chun-Li", 12: "Jin", 13: "Zangief", 14: "Strider", 15: "Morrigan"}
out = {}
def tiles_of(fi, ci, reg):
    ts = set()
    for c, a in fi[1]:
        for x in A.expand(c, a, bank[ci] << 16):
            if x in reg: ts.add(x)
    return ts
for ci, name in IDX.items():
    lo, hi = regs[name]; reg = set(x for x in range(lo, hi + 1) if nb[x])
    r = A.walk_char(rom, ci)
    cat_t = collections.defaultdict(set); anim_t = collections.defaultdict(set)
    ent = r.get("entmap", {})
    # tiles per (cat, anim): walk entries -> frames. entmap gives (cat, anim index of the list start); frames of one list belong to that anim
    # re-walk lists to attribute frames to the list start that reached them
    # entry -> (category, animation index k); its frame pointer is the u32 at entry+4
    for e, (c, k) in ent.items():
        fp = rom.l(e + 4) & 0xffffff
        fi = r["frames"].get(fp)
        if fi: anim_t[(c, k)] |= tiles_of(fi, ci, reg)
    for fp, cats in r["framecat"].items():
        fi = r["frames"][fp]
        if not fi: continue
        ts = tiles_of(fi, ci, reg)
        for c in cats: cat_t[c] |= ts
    out[ci] = dict(name=name, reg=reg, cat_tiles=dict(cat_t), anim_tiles=dict(anim_t), blob=bl[name], framecat={fp: sorted(c) for fp, c in r["framecat"].items()}, frames={fp: tiles_of(fi, ci, reg) for fp, fi in r["frames"].items() if fi}, entmap=ent)
    print(ci, name, len(cat_t), "cats", sum(bl[name][x] for x in set().union(*cat_t.values())) / 1024, "KB tree", flush=True)
pickle.dump(out, open(os.path.join(H, "cats.pkl"), "wb"))
