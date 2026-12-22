#!/usr/bin/env python3
"""lane codetier (RUNTIME 79): the census miss. Leave one group of 8 scripts (or one named route) out; a function the held out fights enter that no training fight entered is a miss
(a function the census would have called 'never in a fight'). Reported per fight: functions and bytes missed, share of fights with one or more, and the same with the MAME census (104 routes) as a second source.
usage: miss.py --census C.pkl --place P.json --agg A.json"""
import argparse, json, pickle, statistics, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
ap = argparse.ArgumentParser()
for k in ("census", "place", "agg"): ap.add_argument("--" + k, required=True)
ap.add_argument("--group", type=int, default=8)
a = ap.parse_args()
C = pickle.load(open(a.census, "rb")); F = [f for f in C["fights"] if f["fn"]]
P = {int(k, 16): v for k, v in json.load(open(a.place)).items()}
agg = {int(k, 16) for k, v in json.load(open(a.agg)).items() if v.get("m", 0) & 4}
for x in F: x["g"] = model.fam(x["route"], a.group)
res = {"host only": [], "host or MAME": []}
for g in sorted({x["g"] for x in F}):
    seen = set().union(*[x["fn"] for x in F if x["g"] != g])
    for x in F:
        if x["g"] != g: continue
        m = {f for f in x["fn"] if f in P and f not in seen}
        res["host only"].append((len(m), sum(P[f][1] for f in m)))
        m2 = {f for f in m if f not in agg}
        res["host or MAME"].append((len(m2), sum(P[f][1] for f in m2)))
print("source | fights | functions missed per fight (mean, max) | bytes missed per fight (mean) | fights with a miss")
for k, v in res.items():
    print("%s | %d | %.1f, %d | %.0f | %.0f%%" % (k, len(v), statistics.mean(x[0] for x in v), max(x[0] for x in v), statistics.mean(x[1] for x in v), 100 * sum(1 for x in v if x[0]) / len(v)))
