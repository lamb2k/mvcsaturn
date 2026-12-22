#!/usr/bin/env python3
"""art75 lane (2026-11-16): shared planner for the complete T5 (all fighter art at 75 x 75 percent) art set.
Wraps mixed_plan.py (rules, block level plan, real MVT2 sizing) and adds
  * every index: 15 selectable fighters, hidden indices 0 and 8, the boss 17, the alternates 18 to 22 (an alternate file holds only what its base file lacks: tiles and blocks),
  * name_extras: blocks of frame records found by the structural ROM scan (aw_scan_frames.py, scan_frames.pkl) that name tiles no animation list names (projectiles, props), so those tiles can shrink too,
  * stored size options used by art75_build.py (blank shrunk tiles as index sentinel, compact block table).
Env as mixed_plan.py plus ART75_SCAN (scan_frames.pkl). Derived game data: outputs stay outside git."""
import os, sys, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import mixed_plan as P, artz_sets as S, artwalk as A

ALT = {18: 6, 19: 3, 20: 1, 21: 11, 22: 15}
LABEL = dict(P.NAMES); LABEL.update({0: "idx0-attract", 8: "idx8-hidden", 17: "boss", 18: "Venom-alt", 19: "Hulk-alt", 20: "War-Machine-alt", 21: "Chun-Li-alt", 22: "Morrigan-alt"})
ALL_CI = [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 0, 8, 17, 18, 19, 20, 21, 22]
RULE_T5 = {"shrink": "ALL"}
_g = {}

def setup():
    """patch mixed_plan's file table to hold hidden and alternate indices too"""
    E = P.env()
    if "G" not in _g:
        G = S.load_all(); _g["G"] = G
        E["files"] = {f["ci"]: f for f in S.file_sets(G)}
        _g["scan"] = pickle.load(open(os.environ.get("ART75_SCAN", "scan_frames.pkl"), "rb"))
    return E

def nonblank(t): return t < len(_g["G"]["nb"]) and bool(_g["G"]["nb"][t])

def scan_blocks(ci):
    """candidate blocks (code | bank, nx, ny) from every structurally valid frame record of the ROM, for character ci: all non blank tiles of the block are in ci's file set"""
    E = setup(); k = ("sb", ci)
    if k in _g: return _g[k]
    rom = E["rom"]; bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16
    walked_t = set(E["files"][ci]["walk"]) | set(E["files"][ci]["tiles"])
    out = set()
    for a, fi in _g["scan"]:
        for c, at in fi[1]:
            nx = ((at >> 8) & 15) + 1; ny = ((at >> 12) & 15) + 1; b = (c | bank, nx, ny)
            ts = [t for t in P.block_tiles(b) if nonblank(t)]
            if ts and all(t in walked_t for t in ts): out.add(b)
    _g[k] = out; return out

def plan(ci, name_extras=None, scale=None):
    """T5 plan for index ci. name_extras: None | 'all' | float f (greedy: take a candidate block only when it covers at least f x (its stored tile count) still unnamed extra tiles)"""
    E = setup(); p = P.plan(ci, dict(RULE_T5), "A", scale)
    if name_extras:
        T = E["files"][ci]["tiles"]; walked = set()
        cd = P.char_data(ci)
        for b in cd["blocks"]: walked.update(t for t in P.block_tiles(b) if t in T)
        U = set(p["full"])                      # extras = full tiles under T5
        sx, sy = scale or tuple(P.RULES["scale"])
        cand = [b for b in sorted(scan_blocks(ci)) if b not in p["shrunk"]]
        cand = [(b, [t for t in P.block_tiles(b) if t in U]) for b in cand]
        cand = [(b, k) for b, k in cand if k]
        if name_extras == "all":
            take = cand
        else:
            take = []; U2 = set(U)
            while True:
                best = None
                for b, k in cand:
                    g = len([t for t in k if t in U2]); mx = (round(16 * b[1] * sx) + 15) // 16; my = (round(16 * b[2] * sy) + 15) // 16
                    if g and g >= name_extras * mx * my and (best is None or g / (mx * my) > best[0]): best = (g / (mx * my), b, k)
                if not best: break
                take.append((best[1], best[2])); U2 -= set(best[2]); cand = [(b, k) for b, k in cand if b != best[1]]
        for b, k in take:
            p["shrunk"][b] = P.shrunk_image(ci, b, sx, sy); p["bscale"][b] = 0; U -= set(k)
        p["full"] = U; p["extras"] = len(U); p["named_blocks"] = len(take)
    return p

def alt_plan(ci, base_p, **kw):
    """alternate index: keep only blocks the base file lacks; full tiles = delta tiles"""
    p = plan(ci, **kw)
    for b in list(p["shrunk"]):
        if b in base_p["shrunk"]: del p["shrunk"][b]; p["bscale"].pop(b, None)
    return p

def plans(**kw):
    out = {}
    for ci in ALL_CI:
        if ci in ALT: continue
        out[ci] = plan(ci, **kw)
    for ci, bci in ALT.items(): out[ci] = alt_plan(ci, out[bci], **kw)
    return out
