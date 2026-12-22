#!/usr/bin/env python3
"""fit lane (2026-11-16): classify the tiles of each character file (region + static walk, tools/gfx/artz_sets.py rule) by evidence and size the classes with the MVT2 encoder.
Evidence sets per character index ci (all HOST or MEASURED, see docs/notes/FIT-TRUTH.md):
  N  natural      drawn in play: the codec lane's observed sets (sets.json :obs, pool, rare), every tile named by an object list in the labelled natural runs (at_tap O lines), and every tile of every frame record that
                  the character's struct showed in those runs (S lines, fit_nat parse): expected tiles of the frame, bank rule of artwalk.py.
  Z  forced       tile of a frame that the engine's own player showed and the sprite builder drew completely in a force-play run (fit_force.lua): the frame is art and bank and format are right.
  sel static call sites of the animation start (fit_sel.py): per (category, animation) pair 'pair' (asked with constants), 'cat' (category asked, animation computed), 'none'.
Classes of a tile of the file: N, else Z with the best static status of the animations that hold it (pair / cat / none), else U (no evidence: not drawn by any run).
usage: fit_truth.py WORKDIR     (WORKDIR holds allan.pkl forced.pkl natall.pkl sel.json nb.npy; env AW_PROG AW_TILES AW_SETS CODEC_WORK)  -> WORKDIR/truth.json"""  plus FIT_COVER (artz cover_tiles.pkl) and FIT_SCAN (artwalk scan_frames.pkl)
import os, sys, json, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, artwalk as A, fit_mvt2 as M

W = sys.argv[1]
al = pickle.load(open(W + "/allan.pkl", "rb")); fz = pickle.load(open(W + "/forced.pkl", "rb")); nat, Oall = pickle.load(open(W + "/natall.pkl", "rb"))
ws = pickle.load(open(os.environ["FIT_COVER"], "rb")); sel = json.load(open(W + "/sel.json")); nb = np.load(W + "/nb.npy")
sets = json.load(open(os.environ["AW_SETS"])); S = sets["sets"]
regs = {k: tuple(v) for k, v in sets["regions"].items() if k not in ("pool", "rare")}
tiles = np.load(os.environ["AW_TILES"], mmap_mode="r"); rom = A.Rom(os.environ["AW_PROG"])
SEL = {1: "War-Machine", 2: "Captain-America", 3: "Hulk", 4: "Wolverine", 5: "Gambit", 6: "Venom", 7: "Spider-Man", 9: "Ryu", 10: "Captain-Commando", 11: "Chun-Li", 12: "Jin", 13: "Zangief", 14: "Strider", 15: "Morrigan", 16: "Mega-Man"}
obs_true = set(S["pool"]) | set(S["rare"]) | Oall
for k in S:
    if k.endswith(":obs"): obs_true |= set(S[k])
pairs_c = {(o["cat"], o["anim"]) for o in sel if o["kind"] == "pair"}; cats_dyn = {o["cat"] for o in sel if o["kind"] == "cat"}; none_sites = sum(1 for o in sel if o["kind"] == "none")
def status(cat, an, natp):
    if (cat, an) in natp: return "nat"
    if (cat, an) in pairs_c: return "pair"
    if cat in cats_dyn: return "cat"
    return "none"
RANK = {"nat": 0, "pair": 1, "cat": 2, "none": 3}
def etiles(ci, fp):
    bank = rom.w(0xe5580 + 2 * ci) // 2; fi = A.frame_info(rom, fp)
    if fi is None: return set()
    return {x for c, a in fi[1] for x in A.expand(c, a, bank << 16) if x < len(nb) and nb[x]}
scan = pickle.load(open(os.environ["FIT_SCAN"], "rb"))   # every structurally valid frame record of the program ROM (aw_scan_frames.py)
def scan_refs(ci, lo, hi):
    """tiles of scan-tier frame records (outside the animation trees) whose tiles fall 95 percent or more in the region, with the character's bank"""
    bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16; out = set()
    for a, fi in scan:
        ex = [x for c, at in fi[1] for x in A.expand(c, at, bank)]
        if ex and sum(1 for x in ex if lo <= x <= hi) >= 0.95 * len(ex): out |= {x for x in ex if x < len(nb) and nb[x]}
    return out
def size(tset):
    c = sorted(tset); r = M.mvt2_size(c, [bytes(np.asarray(tiles[x])) for x in c]); return r
out = {}
for ci, name in SEL.items():
    lo, hi = regs[name]; R = {c for c in range(lo, hi + 1) if nb[c]}; Wk = ws[ci]; F = R | Wk
    natp = nat[ci]["pairs"] if ci in nat else set()
    Nt = set(F & obs_true); Nown = set()
    for fp in (nat[ci]["fps"] if ci in nat else set()): Nown |= etiles(ci, fp) & F
    Nt |= Nown
    Z = set(fz[ci]["proved"] & F) if ci in fz else set()
    # best static status per tile of the walk set, over the animations (ok lists only) that hold the tile
    best = {}
    for a in al[ci]:
        if not a["ok"] or a["badframes"]: continue
        st = status(a["cat"], a["anim"], natp)
        for t in a["tiles"]:
            if t not in best or RANK[st] < RANK[best[t]]: best[t] = st
    cls = {}
    for t in F:
        if t in Nt: cls[t] = "N"
        elif t in Z: cls[t] = "Z-" + best.get(t, "outside")
        else: cls[t] = "U"
    SR = scan_refs(ci, lo, hi)
    for t in F:
        if cls[t] == "U": cls[t] = "U-scan" if t in SR else "U-unref"
    cnt = collections.Counter(cls.values())
    full = size(F)
    keep1 = {t for t in F if cls[t] not in ("Z-none", "U-unref")}                       # drop what only statically unrequested animations draw
    real = {t for t in F if cls[t] == "N" or cls[t].startswith("Z-")}                  # proved real: natural or forced
    keep2 = {t for t in F if cls[t] in ("N", "Z-pair") or False}   # natural plus animations asked with constants: a floor, not safe
    rej = set()
    for a in al[ci]:
        if (not a["ok"] or a["badframes"]): rej |= a["tiles"]
    rej -= Wk
    cs = sorted(F); bits = dict(zip(cs, M.mvt2_tilebits(cs, [bytes(np.asarray(tiles[x])) for x in cs])))
    classkb = {k: round(sum(bits[t] for t in F if cls[t] == k) / 8 / 1024, 1) for k in sorted(set(cls.values()))}
    exkb = {k: round(sum(bits[t] for t in F if cls[t] == k and t in Wk and t not in R) / 8 / 1024, 1) for k in sorted(set(cls.values()))}
    out[name] = dict(classkb=classkb, extra_kb=exkb, ci=ci, file_tiles=len(F), region=len(R), walk=len(Wk), extra=len(Wk - R), region_only=len(R - Wk), counts=dict(cnt), rejected_extra=len(rej),
                     full=full, own_frame_tiles=len(Nown), real=size(real), real_tiles=len(real), keep1=size(keep1), keep2=size(keep2), nat_pairs=len(natp), forced_frames=len(fz[ci]["fps"]) if ci in fz else 0,
                     extra_classes=dict(collections.Counter(cls[t] for t in F if t in Wk and t not in R)))
    o = out[name]
    print("%-17s U-scan %5d U-unref %5d" % (name, cnt["U-scan"], cnt["U-unref"]))
    print("%-17s file %6d | N %6d | Z-pair %5d Z-cat %5d Z-none %5d Z-outside %4d | U %5d | rejected-list tiles %4d | MVT2 full %6.1f KB (%d pages) keep1 %6.1f KB keep2 %6.1f KB" % (
        name, o["file_tiles"], cnt["N"], cnt["Z-pair"], cnt["Z-cat"], cnt["Z-none"], cnt["Z-outside"], cnt["U-scan"] + cnt["U-unref"], len(rej), full["file_bytes"] / 1024, full["pages"], o["keep1"]["file_bytes"] / 1024, o["keep2"]["file_bytes"] / 1024), flush=True)
json.dump(dict(out=out, none_sites=none_sites), open(W + "/truth.json", "w"), indent=1, default=str)
