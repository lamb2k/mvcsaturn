#!/usr/bin/env python3
"""artwalk (lane artwalk-20261116): static walk of the program ROM animation data to the exact tile codes a character can draw.
Formats (read from the 68000 code, listed in docs/notes/ARTWALK.md section 2):
  root table 0xe5524: u32 per character index (= word at struct +0x52 / 2) -> category table (u16 offsets from its base, signed add)
  category -> animation table (u16 offsets from its base, unsigned) -> animation list = 16 byte entries
  entry: u16 a | u16 d0 (0 no display, >0 ticks, bit 15 set = ticks in low bits then a u32 jump target follows the entry) | u32 frame ptr | u32 hit ptr | u16 | u16 hit record
  frame record: u16 type (0 word codes, 4 empty, other long codes) | u16 total | (long) u16 count-1 | u32 offset table | codes
Inputs: --prog prog.bin (data view of the program ROM), --tiles tiles.npy and --sets sets.json (codec lane work folder).
Derived game data: outputs stay outside git."""
import argparse, json, struct, sys, collections
import numpy as np

class Rom:
    def __init__(s, path):
        s.b = open(path, "rb").read()
    def w(s, a): return struct.unpack(">H", s.b[a:a + 2])[0]
    def sw(s, a): return struct.unpack(">h", s.b[a:a + 2])[0]
    def l(s, a): return struct.unpack(">I", s.b[a:a + 4])[0]

ROOT = 0xe5524
HITROOT = 0xe560a

def frame_info(rom, f):
    """-> (kind, [(code16, attr)], byte ranges [(lo, hi)]) or None when the record is not valid"""
    f &= 0xffffff
    if f < 0x100 or f + 12 > 0x400000: return None
    ty, tot = rom.w(f), rom.w(f + 2)
    if ty == 4: return ("skip", [], [(f, f + 4)])
    if ty == 0:
        n = tot
        if n == 0 or n > 200 or f + 10 + 2 * n > 0x400000: return None
        attr = rom.w(f + 4); a2 = rom.l(f + 6)
        ents = [(rom.w(f + 10 + 2 * i), attr) for i in range(n)]
        rng = [(f, f + 10 + 2 * n)]
    else:
        n = rom.w(f + 4) + 1
        if n > 200 or f + 10 + 4 * n > 0x400000: return None
        a2 = rom.l(f + 6)
        ents = [(rom.w(f + 10 + 4 * i), rom.w(f + 12 + 4 * i)) for i in range(n)]
        rng = [(f, f + 10 + 4 * n)]
    if a2 >= 0x400000: return None
    flag = rom.w(a2)
    osz = 2 + 4 * n if flag == 0 else 2 + 4 + 2 * (n - 1)
    rng.append((a2, a2 + osz))
    return ("t%d" % ty if ty else "t0", ents, rng)

def expand(code16, attr, bank):
    nx = ((attr >> 8) & 15) + 1; ny = ((attr >> 12) & 15) + 1
    c = code16 | bank
    out = []
    for y in range(ny):
        for x in range(nx):
            out.append((c & ~15) + ((c + x) & 15) + 16 * y)
    return out

def walk_char(rom, ci, log=None):
    """all animation entries reachable from the character index; returns dict with frames, lists, byte ranges.
    The category tables follow each other from B + first offset; table c has (start[c+1] - start[c]) / 2 words (the last runs to the lowest list)."""
    B = rom.l(ROOT + 4 * ci)
    res = dict(base=B, cats=0, anims=0, entries=0, frames={}, ranges=[], bad=[], rejected=[])
    first = rom.w(B)
    ncat = first // 2
    res["ranges"].append((B, B + first))
    starts = [B + rom.sw(B + 2 * c) for c in range(ncat)]
    for c in range(1, ncat):               # the last word of the root table is not an offset (it points back before the tables): keep the ascending run
        if starts[c] < starts[c - 1]: starts = starts[:c]; break
    ncat = len(starts)
    seen = set()
    lowest = 1 << 30
    for c in range(ncat):
        C = starts[c]
        if c + 1 < ncat: end = starts[c + 1]
        else: end = lowest
        k = 0
        while C + 2 * k < end and k < 4096:
            off = rom.w(C + 2 * k)
            if off and off < 2 * (k + 1):       # an offset that points into the table itself: the table has ended and list data begins (last table)
                break
            if off:
                A = C + off
                lowest = min(lowest, A)
                if c + 1 == ncat: end = lowest
                if A not in seen and not A & 1:
                    res["_cur"] = (c, k)
                    walk_list(rom, A, res, seen)
                    res["anims"] += 1
            k += 1
        res["ranges"].append((C, C + 2 * k)); res["cats"] += 1
    return res

def walk_list(rom, A, res, seen):
    """walk the lists starting at A (follow jump targets); a list is accepted only when every entry is plausible and it ends in a jump entry (or runs into one already seen);
    otherwise it is recorded in res['rejected'] and adds nothing"""
    todo = [A]
    while todo:
        S = todo.pop()
        if S in seen: continue
        E = S; ents = []; frames = {}; jumps = []; ok = True
        while True:
            if E in seen: break
            if E & 1 or E < 0x100 or E + 20 > 0x400000: ok = False; break
            d0 = rom.w(E + 2); fp = rom.l(E + 4) & 0xffffff
            if fp:
                fi = frame_info(rom, fp)
                if fi is None: ok = False; break
                frames[fp] = fi
            ents.append((E, 20 if d0 & 0x8000 else 16))
            if d0 & 0x8000:
                jumps.append(rom.l(E + 16)); break
            E += 16
            if len(ents) > 600: ok = False; break
        if ok and ents:
            for e, n in ents:
                seen.add(e); res["ranges"].append((e, e + n)); res["entries"] += 1
                res.setdefault("entmap", {})[e] = res.get("_cur", (-1, -1))
            res["frames"].update(frames)
            for fp in frames: res.setdefault("framecat", {}).setdefault(fp, set()).add(res.get("_cur", (-1, -1))[0])
            todo.extend(j for j in jumps if j not in seen)
        else:
            res.setdefault("rejected", []).append(S)


def load_gfx(tiles_npy, sets_json):
    tiles = np.load(tiles_npy, mmap_mode="r")
    nb = np.array([bool(np.asarray(tiles[i]).any()) for i in range(len(tiles))])   # solid (non-blank) tile flags, as tools/gfx/char_sets.py
    sets = json.load(open(sets_json))
    return nb, sets

def char_codes(res, regions):
    """-> (entries (code16, attr), region name by best coverage, coverage, stats)"""
    ents = []
    for fp, fi in res["frames"].items():
        if fi and fi[1]: ents.extend(fi[1])
    best = None
    for name, (lo, hi) in regions.items():
        bank = lo & ~0xffff
        n = sum(1 for c, a in ents if lo <= (bank | c) <= hi)
        if best is None or n > best[1]: best = (name, n)
    return ents, best

def static_set(ents, region, nb):
    lo, hi = region; bank = lo & ~0xffff
    inside = set(); outside = set()
    for c, a in ents:
        for t in expand(c, a, bank):
            if lo <= t <= hi:
                if nb[t]: inside.add(t)
            elif t < len(nb) and nb[t]: outside.add(t)
    return inside, outside
