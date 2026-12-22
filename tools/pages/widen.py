#!/usr/bin/env python3
"""lane disc3 (95): numpy version of an_widen.py. First use fills (distinct missed ROMD.BIN sectors) of held out fights against the width of the census lists. HOST (f8 census, 740 fights).
Lists as covan.py builds them: common C (read in >= --common of the training fights), fighter L_c and stage L_s by contrast P(read | on field) - P(read | not) >= delta, built from the other groups; leave one group out.
Extra policies: --sector-close (a list granule pulls the other granules of its 2 KB sector that the training fights read at least once), --prob P (a granule is also listed for an entity when P(read | entity on the field) >= P, whatever it is outside).
usage: an_widen2.py --f8 DIR --allow rompack.allow --grid "common:delta[:prob],..." [--json F]"""
import sys, glob, os, re, argparse, collections, json
import numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--f8", action="append", required=True); ap.add_argument("--allow", required=True)
ap.add_argument("--grid", default="0.5:0.25"); ap.add_argument("--minf", type=int, default=3); ap.add_argument("--group", type=int, default=8)
ap.add_argument("--skip", default="t001,t002"); ap.add_argument("--json", default=None); ap.add_argument("--only", default="", help="comma list of held out kinds to evaluate (default all)")
a = ap.parse_args()
AL = open(a.allow, "rb").read()
core = np.array([AL[g * 8] & 1 for g in range(65536)], bool)
skip = set(x for x in a.skip.split(",") if x)
F = []
for d in a.f8:
    for f in sorted(glob.glob(d + "/*.f8") + glob.glob(d + "/*/*.f8")):
        name = os.path.basename(f)[:-3]
        if name in skip: continue
        cur = None
        for l in open(f):
            w = l.split()
            if not w: continue
            if w[0] == "fight":
                cur = dict(route=name, stage=int(w[3]), chars=[int(x) for x in w[5:9]], g={}); F.append(cur)
            else:
                p = int(w[0]); m = int(w[3], 16)
                if m: cur["g"][p] = cur["g"].get(p, 0) | m
N = len(F)
M = np.zeros((N, 65536), np.uint8)
for i, x in enumerate(F):
    for p, m in x["g"].items():
        for k in range(64):
            if m >> k & 1: M[i, p * 64 + k] = 1
M[:, core] = 0
FAM = re.compile(r"([a-z])(\d{3})$")
def grp(x):
    m = FAM.match(x["route"])
    return "%s%d" % (m[1], (int(m[2]) - 1) // a.group) if m else x["route"]
def kind(x):
    r = x["route"]; m = FAM.match(r)
    if r.startswith("L") or r == "full1p_boss": return "ladder"
    if m: return {"c": "versus bots", "a": "assist bots", "y": "hyper bots", "m": "mash bots", "x": "hidden bots", "h": "hidden 1P", "s": "stage bots", "z": "lose bots"}.get(m[1], "family " + m[1])
    return "recorded"
G = np.array([grp(x) for x in F]); K = np.array([kind(x) for x in F]); ST = np.array([x["stage"] for x in F])
CH = [set(x["chars"]) for x in F]
HAS = {c: np.array([c in s for s in CH]) for c in {c for s in CH for c in s}}
print("fights %d groups %d" % (N, len(set(G))), flush=True)
def blob(n): return 0 if n == 0 else (((8 + 2 * n + 63) // 64) * 64 + 64 * n + 63) // 64 * 64
sec_of = np.arange(65536) // 32
def nsec(mask): return len(np.unique(sec_of[mask]))
def run(common, delta, ds, sclose):
    rows = []
    for gname in sorted(set(G)):
        tr = G != gname; ho = np.nonzero(~tr)[0]
        n = int(tr.sum()); Mt = M[tr]; cnt = Mt.sum(0, dtype=np.int32)
        C = cnt >= common * n
        need_c = {c for i in ho for c in CH[i]}; need_s = {int(ST[i]) for i in ho}
        L = {}; S = {}
        def lst(rowsel, k, tot_cnt):
            v = M[rowsel].sum(0, dtype=np.int32); v = np.where(C, 0, v)
            out = n - k
            if k < (a.minf if rowsel is not None else 2): return v >= 1
            sel = (v / k - ((tot_cnt - v) / out if out else 0)) >= delta
            if prob: sel = sel | (v / k >= prob)
            return sel & (v >= 1)
        for c in need_c:
            rs = tr & HAS[c]; k = int(rs.sum())
            if k == 0: L[c] = np.zeros(65536, bool); continue
            v = np.where(C, 0, M[rs].sum(0, dtype=np.int32)); out = n - k
            sel = (v >= 1) if k < a.minf else ((v / k - ((cnt - v) / out if out else 0)) >= delta)
            L[c] = sel & (v >= 1)
        for s in need_s:
            rs = tr & (ST == s); k = int(rs.sum())
            if k == 0: S[s] = np.zeros(65536, bool); continue
            v = np.where(C, 0, M[rs].sum(0, dtype=np.int32)); out = n - k
            sel = (v >= 1) if k < 2 else ((v / k - ((cnt - v) / out if out else 0)) >= ds)
            S[s] = sel & (v >= 1)
        if sclose:      # sectors: granules the training fights read at least once in a sector that one list granule touches
            anyread = cnt >= 1
            def cl(b):
                hit = np.zeros(2048, bool); hit[np.unique(sec_of[b])] = True
                return b | (hit[sec_of] & anyread & ~core)
            C = cl(C); L = {c: cl(b) for c, b in L.items()}; S = {s: cl(b) for s, b in S.items()}
        for i in ho:
            P = C.copy()
            for c in CH[i]: P |= L[c]
            P |= S[int(ST[i])]
            miss = (M[i] == 1) & ~P
            ar = blob(int(C.sum())) + sum(blob(int(L[c].sum())) for c in CH[i]) + blob(int(S[int(ST[i])].sum()))
            rows.append((F[i]["route"], K[i], int(ST[i]), tuple(F[i]["chars"]), int(M[i].sum()), int(miss.sum()), nsec(miss), ar, int(P.sum())))
    return rows
res = {}
for spec in a.grid.split(","):
    w = spec.split(":"); common = float(w[0]); delta = float(w[1]); prob = float(w[2]) if len(w) > 2 and w[2] not in ("", "0") else delta; sc = len(w) > 3 and w[3] == "s"
    rows = run(common, delta, prob, sc); res[spec] = rows; n = len(rows)
    print("common %.2f delta(fighter) %.2f delta(stage) %.2f sclose %d: fights %d | missed granules %.1f | missed sectors %.1f | arena KB mean %.0f p90 %.0f max %.0f | over 280 KB: %d" % (
        common, delta, prob, sc, n, sum(r[5] for r in rows) / n, sum(r[6] for r in rows) / n, sum(r[7] for r in rows) / n / 1024, np.percentile([r[7] for r in rows], 90) / 1024, max(r[7] for r in rows) / 1024, sum(1 for r in rows if r[7] > 286720)), flush=True)
    bk = collections.defaultdict(list)
    for r in rows: bk[r[1]].append(r)
    print("    " + " | ".join("%s %.0f sec %.0f KB" % (k, sum(r[6] for r in v) / len(v), sum(r[7] for r in v) / len(v) / 1024) for k, v in sorted(bk.items())), flush=True)
if a.json: json.dump(res, open(a.json, "w"))
