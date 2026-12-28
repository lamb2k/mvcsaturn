#!/usr/bin/env python3
"""mixed lane (2026-11-16): mixed sharpness art plan for one fighter. Splits the fighter's tiles by animation category (rules in mixed_rules.json) into
  full tiles (stored as the CPS tile) and shrunk blocks (stored at sx x sy, default 75 x 75 percent, block mode of fit_scale.py: every unique block is resampled alone in the index domain,
  cut into 16x16 tiles from its top left corner, identical tiles shared). A block drawn by any full animation is full (policy A: shrunk copy and full tiles may both exist for overlapping blocks;
  policy B: a shrunk block that shares a tile with the full set is promoted to full; policy C: per block, the cheaper of the two by tile count, greedy).
plan(ci, tier|rule, policy) -> dict(full_tiles set, shrunk {block: (mx, my, [tile bytes])}, ...) ; sizes via fit_mvt2.mvt2_size.
Env: AW_PROG AW_TILES AW_SETS AW_ARTCENSUS CODEC_WORK FIT_ALLAN (fit lane allan.pkl). Derived game data: outputs stay outside git."""
import os, sys, json, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import artwalk as A, fit_frame as F, fit_scale as FS, fit_mvt2 as M

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = json.load(open(os.path.join(HERE, "mixed_rules.json")))
_cache = {}
NAMES = {1: "War-Machine", 2: "Captain-America", 3: "Hulk", 4: "Wolverine", 5: "Gambit", 6: "Venom", 7: "Spider-Man", 9: "Ryu", 10: "Captain-Commando", 11: "Chun-Li", 12: "Jin", 13: "Zangief", 14: "Strider", 15: "Morrigan", 16: "Mega-Man"}

def env():
    if "rom" not in _cache:
        _cache["rom"] = A.Rom(os.environ["AW_PROG"]); _cache["tiles"] = np.load(os.environ["AW_TILES"], mmap_mode="r")
        _cache["allan"] = pickle.load(open(os.environ["FIT_ALLAN"], "rb"))
        import artz_sets as S
        G = S.load_all(); _cache["files"] = {f["ci"]: f for f in S.file_sets(G) if f["kind"] == "select"}
    return _cache

def tile_code(code, tx, ty): return (code & ~15) + ((code + tx) & 15) + 16 * ty

def is_shrunk(rule, ci, cat, anim):
    """rule = dict with 'shrink': 'ALL' | {cat(str): 'all' | [anims]} ; per character table rule['per_character'][str(ci)] may replace it"""
    sh = rule.get("per_character", {}).get(str(ci), rule)["shrink"]
    if sh == "ALL": return True
    v = sh.get(str(cat))
    return v == "all" or (isinstance(v, list) and anim in v)

def char_data(ci):
    """-> dict(frames {fp: set((cat, anim))}, blocks {block: set(fp)}, file tiles set, bank)"""
    E = env(); key = ("cd", ci)
    if key in _cache: return _cache[key]
    rom = E["rom"]; bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16
    fr = collections.defaultdict(set)
    for a in E["allan"][ci]:
        if not a["frames"]: continue                       # every list whose frame records parse (FIT-TRUTH: rejected lists have no parsing frame)
        for fp in a["frames"]: fr[fp].add((a["cat"], a["anim"]))
    blocks = collections.defaultdict(set)
    for fp in fr:
        for c, at, x, y in F.frame_blocks(rom, fp):
            blocks[(c | bank, ((at >> 8) & 15) + 1, ((at >> 12) & 15) + 1)].add(fp)
    d = dict(frames=dict(fr), blocks=dict(blocks), tiles=set(E["files"][ci]["tiles"]), bank=bank)
    _cache[key] = d; return d

def block_tiles(b):
    code, nx, ny = b
    return [tile_code(code, tx, ty) for ty in range(ny) for tx in range(nx)]

def shrunk_image(ci, b, sx, sy):
    """resample one block (block mode of fit_scale) -> (mx, my, [tile bytes]) with blank tiles kept as None (positions are kept: the block table addresses tiles row major)"""
    k = ("img", ci, b, sx, sy)
    if k in _cache: return _cache[k]
    E = env(); tiles = E["tiles"]; code, nx, ny = b
    cv = np.zeros((16 * ny, 16 * nx), np.uint8)
    for ty in range(ny):
        for tx in range(nx):
            t = tile_code(code, tx, ty)
            if t < len(tiles): cv[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16] = F.tile_pixels(bytes(np.asarray(tiles[t])))
    rs = FS.resample(cv, sx, sy)
    H = (rs.shape[0] + 15) // 16 * 16; W = (rs.shape[1] + 15) // 16 * 16
    can = np.zeros((H, W), np.uint8); can[:rs.shape[0], :rs.shape[1]] = rs
    out = []
    for ty in range(0, H, 16):
        for tx in range(0, W, 16):
            t = can[ty:ty + 16, tx:tx + 16]
            out.append(FS.pack_tile(t) if t.any() else None)
    r = (W // 16, H // 16, out); _cache[k] = r; return r

def plan(ci, rule, policy="A", scale=None, rest_scale=None):
    cd = char_data(ci); sx, sy = scale or tuple(RULES["scale"])
    fcls = {fp: all(is_shrunk(rule, ci, c, a) for c, a in cs) for fp, cs in cd["frames"].items()}   # True = every animation of the frame shrinks it
    full_b, shr_b = set(), set()
    for b, fps in cd["blocks"].items(): (shr_b if all(fcls[f] for f in fps) else full_b).add(b)
    T = cd["tiles"]; walked = set()
    for b in cd["blocks"]: walked.update(t for t in block_tiles(b) if t in T)
    extras = T - walked                       # file tiles no walked block names (drawn by objects outside the animation lists: projectiles, props): the block table has no entry, they stay full in every tier
    need_full = {t for b in full_b for t in block_tiles(b) if t in T} | extras
    if policy in ("B", "C"):
        for b in sorted(shr_b, key=lambda b: -len(block_tiles(b))):
            ov = [t for t in block_tiles(b) if t in T and t in need_full]
            if not ov: continue
            new_full = [t for t in block_tiles(b) if t in T and t not in need_full]
            if policy == "C":
                img = shrunk_image(ci, b, sx, sy)
                if sum(1 for x in img[2] if x is not None) < len(new_full): continue   # shrunk copy is cheaper than promoting
            shr_b.discard(b); full_b.add(b); need_full.update(new_full)
    if policy == "D":
        # twice: every block of a shrunk frame also gets a shrunk copy (a per frame flag chooses the copy at draw time); full tiles stay for the frames that need them
        shr_b = {b for b, fps in cd["blocks"].items() if any(fcls[f] for f in fps)}
    shrunk = {b: shrunk_image(ci, b, sx, sy) for b in sorted(shr_b)}
    bscale = {b: 0 for b in shrunk}
    if rest_scale:       # graded: blocks of the rule's frames at (sx, sy), every other block at rest_scale (a second scale id in the block table entry)
        for b in sorted(full_b):
            shrunk[b] = shrunk_image(ci, b, *rest_scale); bscale[b] = 1
        need_full = set(extras); full_b = set()
    return dict(ci=ci, full=need_full, shrunk=shrunk, bscale=bscale, scales=[(sx, sy)] + ([tuple(rest_scale)] if rest_scale else []), nfull_blocks=len(full_b), nshrunk_blocks=len(shr_b), nfull_blocks_shared=sum(1 for b in shr_b if b in full_b), extras=len(extras),
                frames_full=sum(1 for v in fcls.values() if not v), frames_shrunk=sum(1 for v in fcls.values() if v), file_tiles=len(T), fcls=fcls)

def layout(p, dedupe=False):
    """stored tile list: full tiles at their CPS codes, shrunk tiles (unique by content) at virtual codes after the highest real code.
    -> codes sorted, tile bytes in code order, flags per stored tile (0 full, 1 shrunk), block table [(code, nx, ny, vbase, mx, my)] (vbase row major, 0xFFFFFFFF = blank tile slot)"""
    tiles = env()["tiles"]
    top = (max(max(p["full"], default=0), max(env()["files"][p["ci"]]["tiles"], default=0)) + 16) & ~15
    uniq = {}; vcode = top; btab = []; vlist = []
    for b, (mx, my, tl) in p["shrunk"].items():
        slots = []
        for t in tl:
            if t is None: t = bytes(128)
            if not dedupe:
                slots.append(vcode); vlist.append((vcode, t)); vcode += 1; continue
            if t not in uniq: uniq[t] = vcode; vlist.append((vcode, t)); vcode += 1
            slots.append(uniq[t])
        btab.append((b, mx, my, slots))
    codes = sorted(p["full"]); tb = [bytes(np.asarray(tiles[c])) for c in codes]
    codes += [c for c, _ in vlist]; tb += [t for _, t in vlist]
    flags = [0] * len(p["full"]) + [1] * len(vlist)
    return codes, tb, flags, btab

def size(p, dedupe=False):
    """real MVT2 encode of the stored set (+ block table bytes, see MIXED.md: 6 B a block plus 2 B per slot)"""
    codes, tb, flags, btab = layout(p, dedupe)
    r = M.mvt2_size(codes, tb)
    r["btab_bytes"] = sum(6 + (2 * len(s) if dedupe else 0) for _, _, _, s in btab)
    r["nidx"] = sum(n for _, n in M.segments(codes))
    r["stored_full"] = len(p["full"]); r["stored_shrunk"] = len(codes) - len(p["full"])
    r["pages"] = (r["file_bytes"] + r["btab_bytes"] + 4095) // 4096
    r["pages_f"] = (r["file_bytes"] + r["btab_bytes"]) / 4096.0
    return r
