#!/usr/bin/env python3
"""artz lane (2026-11-16): the tile set of every character index from the static walk (tools/gfx/artwalk.py), against the char_sets.py regions.
walk_sets() -> {character index: set of non-blank tile codes a frame of its animation tree can draw} (bank from the table at 0xe5580, as aw_table_hidden.py).
Run as a script it splits each set into own region, another character's region, resident common art (observed pool or rare set), and outside every set,
and writes cover.json (and cover_tiles.pkl) in the cwd. Env: AW_PROG (program ROM data view), AW_TILES, AW_SETS (codec lane work folder). Derived game data stays outside git."""
import os, sys, json, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, artwalk as A

# character index (word at struct +0x52 / 2) -> region name (ARTWALK section 3; checked against the best coverage by the script below)
SELECT = {1: "War-Machine", 2: "Captain-America", 3: "Hulk", 4: "Wolverine", 5: "Gambit", 6: "Venom", 7: "Spider-Man", 9: "Ryu", 10: "Captain-Commando",
          11: "Chun-Li", 12: "Jin", 13: "Zangief", 14: "Strider", 15: "Morrigan", 16: "Mega-Man"}
# hidden and alternate indices (ARTWALK section 3): alternates share most data with a selectable character
HIDDEN = {0: None, 8: None, 17: None, 18: 6, 19: 3, 20: 1, 21: 11, 22: 15}
HIDDEN_NAME = {0: "idx0 (attract/other)", 8: "idx8 (hidden, Mega Man bank 0)", 17: "idx17 (boss)", 18: "Venom alt", 19: "Hulk alt", 20: "War Machine alt", 21: "Chun-Li alt", 22: "Morrigan alt"}

def load():
    nb, sets = A.load_gfx(os.environ["AW_TILES"], os.environ["AW_SETS"])
    rom = A.Rom(os.environ["AW_PROG"])
    return nb, sets, rom

def walk_sets(rom, nb):
    bank = [rom.w(0xe5580 + 2 * i) // 2 for i in range(23)]
    out = {}
    for ci in range(23):
        r = A.walk_char(rom, ci)
        t = set()
        for fp, fi in r["frames"].items():
            if not fi: continue
            for c, a in fi[1]:
                for x in A.expand(c, a, bank[ci] << 16):
                    if x < len(nb) and nb[x]: t.add(x)
        out[ci] = t
    return out, bank

if __name__ == "__main__":
    nb, sets, rom = load()
    regs = {k: tuple(v) for k, v in sets["regions"].items() if k not in ("pool", "rare")}
    S = sets["sets"]; pool = set(S["pool"]); rare = set(S["rare"])
    def region_of(x):
        for k, (lo, hi) in regs.items():
            if lo <= x <= hi: return k
        return None
    ws, bank = walk_sets(rom, nb)
    out = {}
    for ci, t in ws.items():
        cnt = collections.Counter(region_of(x) or ("pool" if x in pool else "rare" if x in rare else "outside") for x in t)
        best = cnt.most_common(1)[0][0] if cnt else None
        if ci in SELECT: assert best == SELECT[ci], (ci, best)
        out[ci] = dict(bank=bank[ci], tiles=len(t), by_class=dict(cnt), main=best)
        print(ci, "bank", bank[ci], "tiles", len(t), "main", best, dict(cnt.most_common(6)), flush=True)
    json.dump(out, open("cover.json", "w"), indent=1)
    pickle.dump(ws, open("cover_tiles.pkl", "wb"))
