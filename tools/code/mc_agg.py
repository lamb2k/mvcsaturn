#!/usr/bin/env python3
"""lane matchcode: aggregate the MAME owner census (tools/code/mc_tap.lua) of many routes into one record per function.
usage: mc_agg.py --tr DIR --out agg.json [--routes a,b,c | all in DIR]
tr/NAME/fn.tsv rows: addr modebits owner_lo owner_hi calls inter_lo inter_hi union_lo union_hi slotbits any_lo any_hi
(masks over character code >> 1; mode bit k = game mode word 0xff4104 >> 2 == k: 0 title, 1 select, 2 fight, 3 win, 4 continue)
Output (outside git, derived from the game): {hex addr: {"m": modebits, "r": [route names], "n": calls, "own": owner mask, "int": field intersection over all routes, "uni": union,
 "slots": player struct slot bits, "any": any-register owner mask, "rn": {route: calls}}}"""
import argparse, json, pathlib

ap = argparse.ArgumentParser()
ap.add_argument("--tr", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--routes", default=None)
a = ap.parse_args()
tr = pathlib.Path(a.tr)
names = a.routes.split(",") if a.routes else sorted(p.name for p in tr.iterdir() if (p / "fn.tsv").exists())
F = {}
for n in names:
    p = tr / n / "fn.tsv"
    if not p.exists():
        continue
    for l in p.read_text().split("\n"):
        w = l.split()
        if len(w) != 12:
            continue
        ad = int(w[0], 16)
        mb, ol, oh, calls, il, ih, ul, uh, sl, al, ah = (int(x) for x in w[1:])
        r = F.setdefault(ad, {"m": 0, "r": [], "n": 0, "own": 0, "int": None, "uni": 0, "slots": 0, "any": 0, "rn": {}})
        r["m"] |= mb
        r["r"].append(n)
        r["n"] += calls
        r["own"] |= ol | oh << 32
        iv = il | ih << 32
        r["int"] = iv if r["int"] is None else r["int"] & iv
        r["uni"] |= ul | uh << 32
        r["slots"] |= sl
        r["any"] |= al | ah << 32
        r["rn"][n] = calls
json.dump({f"{k:x}": v for k, v in F.items()}, open(a.out, "w"))
print(len(names), "routes,", len(F), "functions entered")
