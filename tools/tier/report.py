#!/usr/bin/env python3
"""lane codetier (RUNTIME 79): the census tables (markdown) from census.pkl and place.json. usage: report.py census.pkl place.json agg_all.json"""
import sys, pickle, json, collections, statistics, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
C = pickle.load(open(sys.argv[1], "rb")); P = {int(k, 16): v for k, v in json.load(open(sys.argv[2])).items()}
agg = {int(k, 16): v for k, v in json.load(open(sys.argv[3])).items()}
F = [f for f in C["fights"] if f["fn"]]; R = C["routes"]
fam = collections.Counter(); fam_f = collections.Counter()
for r in R: fam[model.fam(r, 10 ** 6)[0] if r[0] in "acsmxyzhtv" and r[1:].isdigit() else "named"] += 1
for x in F: fam_f[model.fam(x["route"], 10 ** 6)[0] if x["route"][0] in "acsmxyzhtv" and x["route"][1:].isdigit() else "named"] += 1
print("### A. The pool\n\n| family | routes | fights |\n| --- | ---: | ---: |")
for k in sorted(fam): print("| %s | %d | %d |" % (k, fam[k], fam_f[k]))
print("| all | %d | %d |\n" % (sum(fam.values()), len(F)))
tier = {a: v[0] for a, v in P.items()}; SZ = {a: v[1] for a, v in P.items()}
cart = [a for a in P if tier[a] == "cart"]
print("### B. Cart tier code by phase (functions entered in at least one route; union)\n\n| phase | cart functions | KB | hi + lo functions | KB |\n| --- | ---: | ---: | ---: | ---: |")
ph = {0: "title and attract", 1: "select", 2: "stage card and VS", 3: "fight", 4: "win", 5: "continue", 6: "game over", 7: "other"}
U = {p: set() for p in ph}
for r, d in R.items():
    for p, s in d.items(): U[p] |= s
for p in ph:
    c = [a for a in cart if a in U[p]]; h = [a for a in P if tier[a] != "cart" and a in U[p]]
    print("| %s | %d | %.1f | %d | %.1f |" % (ph[p], len(c), sum(SZ[a] for a in c) / 1024, len(h), sum(SZ[a] for a in h) / 1024))
nf = set().union(*[U[p] for p in ph if p != 3]); only = [a for a in cart if a in nf and a not in U[3]]
anyp = set().union(*U.values()); never = [a for a in cart if a not in anyp]
print("\nBoundary only (entered outside fights, never in a fight): %d cart functions, %.1f KB. Entered in no phase of any route: %d, %.1f KB.\n" % (len(only), sum(SZ[a] for a in only) / 1024, len(never), sum(SZ[a] for a in never) / 1024))
n = len(F); cnt = collections.Counter()
for x in F: cnt.update(f for f in x["fn"] if f in P)
print("### C. Cart tier by the share of fights that enter a function (host runner)\n\n| share | functions | KB |\n| --- | ---: | ---: |")
for lo, hi in [(0, 0), (1e-9, 0.05), (0.05, 0.25), (0.25, 0.5), (0.5, 0.9), (0.9, 1.01)]:
    s = [a for a in cart if (lo == hi == 0 and cnt[a] == 0) or (lo > 0 and lo <= cnt[a] / n < hi)]
    print("| %s | %d | %.1f |" % ("0 (never)" if lo == hi == 0 else "%.2f to %.2f" % (lo if lo > 1e-6 else 0, min(hi, 1)), len(s), sum(SZ[a] for a in s) / 1024))
b = collections.defaultdict(list)
for x in F:
    k = "recorded and named routes" if not (x["route"][0] in "acsmxyzhtv" and x["route"][1:].isdigit()) else "bot scripts"
    b[k].append(sum(SZ[a] for a in x["fn"] if tier.get(a) == "cart") / 1024)
print("\nCart tier KB entered in a whole fight: " + "; ".join("%s mean %.0f, median %.0f, max %.0f (%d fights)" % (k, statistics.mean(v), statistics.median(v), max(v), len(v)) for k, v in b.items()) + "\n")
used = set().union(*[f["fn"] for f in F])
blind = [a for a in P if a in agg and a not in anyp and agg[a]["n"] > 0]
print("Host blind spot: %d resident functions (%.1f KB; hi %d, lo %d, cart %d) ran in the 104 MAME routes (agg_all.json) and in no phase of any host replay (the runner executes them natively): the MAME census is the evidence for them.\n" % (len(blind), sum(P[a][1] for a in blind) / 1024, sum(1 for a in blind if tier[a] == "hi"), sum(1 for a in blind if tier[a] == "lo"), sum(1 for a in blind if tier[a] == "cart")))
