#!/usr/bin/env python3
"""squash lane: does a legal VDP2 VRAM access cycle pattern exist when NBG0 and NBG1 are zoomed out (reduction class 1/2: 2 name reads and 2 cell reads each) and NBG2 stays 1x?
Random search over layouts (which banks hold each layer's map and cells) and slot permutations, judged by the kit's own rule checker (kit/tools/vdp2_cycle_check.py, regression rules, not a model of the console).
HOST. A PASS means the kit rules are met, nothing more; the console is UNRUN."""
import sys, os, random, itertools
sys.path.insert(0, os.environ.get("KIT_TOOLS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "kit", "tools"))
import vdp2_cycle_check as V
BANKS = V.BANKS
def judge(codes, layers):
    return V.check(codes, layers, {0, 1, 2}, True, True, "p")
def try_layout(mapb, cellb, red, rng, iters):
    layers = [V.make_layer(0, 16, red[0], False, set(mapb[0]), set(cellb[0])), V.make_layer(1, 16, red[1], False, set(mapb[1]), set(cellb[1])), V.make_layer(2, 16, 1, False, set(mapb[2]), set(cellb[2])), None]
    rows = {}
    for b in BANKS:
        r = []
        for n in range(3):
            if b in mapb[n]: r += [n] * layers[n]["req_pn"]
            if b in cellb[n]: r += [n + 4] * layers[n]["req_cg"]
        if len(r) > 6: return None
        rows[b] = r
    best = None
    for _ in range(iters):
        codes = {}
        for b in BANKS:
            r = rows[b] + [0xe, 0xe]   # two CPU slots (a run) if room
            r = r[:8]
            while len(r) < 8: r.append(0xf)
            # CPU run preceded by no access: build the row as [NA, CPU, CPU?] placed at random rotation
            rest = [c for c in r if c not in (0xe, 0xf)]
            rng.shuffle(rest)
            pos = rng.randrange(8); row = [None] * 8
            row[pos] = 0xf; row[(pos + 1) % 8] = 0xe
            free = [i for i in range(8) if row[i] is None]; rng.shuffle(free)
            for c in rest: row[free.pop()] = c
            for i in free: row[i] = 0xf
            codes[b] = row
        e, w, _ = judge(codes, layers)
        if best is None or len(e) < best[0]: best = (len(e), codes, e)
        if not e: return best
    return best
if __name__ == "__main__":
    rng = random.Random(1); found = []
    sets = [("A0",), ("A1",), ("B0",), ("B1",), ("A0", "A1"), ("B0", "B1"), ("A1", "B0"), ("A1", "B1"), ("A0", "B0"), ("A0", "B1"), ("B0", "B1", "A1")]
    for trial in range(400):
        mapb = [rng.choice([("A0",), ("A1",), ("B0",), ("B1",)]) for _ in range(3)]
        cellb = [rng.choice(sets) for _ in range(3)]
        res = try_layout(mapb, cellb, (2, 2), rng, 300)
        if res and res[0] == 0: found.append((mapb, cellb, res[1]))
    print("layouts tried 400, legal under the kit rules:", len(found))
    for mapb, cellb, codes in found[:3]:
        print("maps", mapb, "cells", cellb)
        for b in BANKS: print("  ", b, [V.CODE_NAME.get(c) for c in codes[b]])
