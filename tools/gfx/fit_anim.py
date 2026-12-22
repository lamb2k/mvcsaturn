#!/usr/bin/env python3
"""fit lane (2026-11-16): per animation tile sets for every character index, for the force-play MAME run and the walk-only classification.
animations(rom, nb, ci) -> list of dict(cat, anim, A (list start), entries [(entry addr, frame ptr, d0)], tiles set (non-blank tiles of every frame the list reaches, jumps followed), frames set)
Same formats and bank rule as artwalk.py / artz_cover.py. Env: AW_PROG AW_TILES AW_SETS. Derived game data: outputs stay outside git."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artwalk as A

def cat_tables(rom, ci):
    B = rom.l(A.ROOT + 4 * ci)
    first = rom.w(B); ncat = first // 2
    starts = [B + rom.sw(B + 2 * c) for c in range(ncat)]
    for c in range(1, ncat):
        if starts[c] < starts[c - 1]: starts = starts[:c]; break
    return B, starts

def list_reach(rom, S, limit=4000):
    """entries and frames reachable from list start S: sequential 16 or 20 byte entries, jump targets followed. -> (entries [(addr, fp, d0)], ok)"""
    todo = [S]; seen = set(); ents = []
    while todo:
        E = todo.pop()
        while E not in seen:
            if E & 1 or E < 0x100 or E + 20 > 0x400000 or len(ents) > limit: return ents, False
            seen.add(E)
            d0 = rom.w(E + 2); fp = rom.l(E + 4) & 0xffffff
            ents.append((E, fp, d0))
            if d0 & 0x8000:
                todo.append(rom.l(E + 16)); break
            E += 16
    return ents, True

def animations(rom, nb, ci):
    bank = rom.w(0xe5580 + 2 * ci) // 2
    B, starts = cat_tables(rom, ci)
    ncat = len(starts); res = []; lowest = 1 << 30
    for c in range(ncat):
        C = starts[c]; end = starts[c + 1] if c + 1 < ncat else 1 << 30
        k = 0
        # first pass for the last table: its end is the lowest list start seen
        while C + 2 * k < end and k < 4096:
            off = rom.w(C + 2 * k)
            if off and off < 2 * (k + 1): break
            if off:
                Ad = C + off; lowest = min(lowest, Ad)
                if c + 1 == ncat: end = lowest
                ents, ok = list_reach(rom, Ad)
                tiles = set(); frames = set(); badf = 0
                for (E, fp, d0) in ents:
                    if not fp: continue
                    fi = A.frame_info(rom, fp)
                    if fi is None: badf += 1; continue
                    frames.add(fp)
                    for code, attr in fi[1]:
                        for x in A.expand(code, attr, bank << 16):
                            if x < len(nb) and nb[x]: tiles.add(x)
                res.append(dict(ci=ci, cat=c, anim=k, A=Ad, entries=ents, ok=ok, tiles=tiles, frames=frames, badframes=badf))
            k += 1
    return res
