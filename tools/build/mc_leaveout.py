#!/usr/bin/env python3
"""leave-out test of a groups spec: for routes the spec was NOT built from, which functions does a fight enter that are neither resident nor in a preloaded group (the picked fighters' C groups)?
usage: leaveout.py --spec spec.json --res res.txt --tr TRDIR --routes a,b,c [--sizes sizeU.json] [--all-chars]
Per route: entered functions, resident, preloaded, outside (functions / groups / KB of groups), and the groups that would load on demand."""
import argparse, json, pathlib, collections
ap = argparse.ArgumentParser()
ap.add_argument("--spec", required=True); ap.add_argument("--res", required=True); ap.add_argument("--tr", required=True); ap.add_argument("--routes", required=True)
ap.add_argument("--sizes", default="sizeU.json"); ap.add_argument("--fight-only", action="store_true", help="count only entries made in a fight (mode bit 2)")
a = ap.parse_args()
spec = json.load(open(a.spec))
size = {int(k, 16): v[1] for k, v in json.load(open(a.sizes)).items()}
res = {int(x, 16) for x in pathlib.Path(a.res).read_text().split()}
grp = {}
meta = {}
for i, g in enumerate(spec["groups"]):
    meta[i] = g
    for x in g["funcs"]: grp[int(x, 16)] = i
tot = collections.Counter(); rows = []
for n in a.routes.split(","):
    p = pathlib.Path(a.tr) / n
    fr = [l.split() for l in (p / "frames.tsv").read_text().splitlines()]
    picks = set()
    for w in fr:
        if int(w[1]) == 2: picks |= {int(x, 16) for x in w[2:6]}
    ent = {}
    for l in (p / "fn.tsv").read_text().splitlines():
        w = l.split()
        if len(w) != 12: continue
        f = int(w[0], 16); mb = int(w[1]); calls = int(w[4])
        if a.fight_only and not mb & 4: continue
        ent[f] = calls
    nres = nre = 0; out = collections.defaultdict(int); pre = 0
    for f, c in ent.items():
        if f in res: nres += 1; continue
        g = grp.get(f)
        if g is None: out["(not in any group)"] += 1; continue
        m = meta[g]
        if m["type"] == "char" and picks and m["char"] in picks: pre += 1; continue
        out[m["name"]] += 1
    kb = sum(sum(size.get(int(x, 16), 64) for x in meta[next(i for i in meta if meta[i]['name'] == nm)]['funcs']) for nm in out if nm != "(not in any group)") / 1024 if out else 0
    rows.append((n, len(ent), nres, pre, sum(out.values()), len(out), round(kb), dict(out)))
for r in rows:
    print(f"{r[0]:14s} entered {r[1]:5d} resident {r[2]:5d} preloaded {r[3]:4d} OUTSIDE {r[4]:4d} functions in {r[5]:2d} groups ({r[6]} KB): {r[7]}")
print("routes", len(rows), "with outside functions", sum(1 for r in rows if r[4]), "sum groups", sum(r[5] for r in rows), "max groups", max(r[5] for r in rows))
