#!/usr/bin/env python3
"""(lane diskahead, RUNTIME 81: access policies on the held-out misses; the header below is missan.py)
lane align2 (RUNTIME 73): the shape of the granule misses of a fight, from the host fight window census (.f8, lane align BCF8 format), to size the fallback of the granule arena. HOST (reads of the program ROM data view by the lifted game).
Lists are built as covan.py does (common + fighters + stage, attribution by delta), leave one script group out, and for every held out fight the granules it read that the core pack and the lists lack are counted
as distinct 4 KB pieces, distinct 2 KB sectors (the unit one disc read gives), distinct aligned runs of 4 / 8 / 16 granules and granules.
usage: missan.py --f8 DIR [--f8 DIR ...] --allow rompack.allow [--delta 0.25] [--common 0.5] [--group 8] [--extra DIR]   (--extra: lists dir of a second set, e.g. census2, merged into the training fights)"""
import sys, glob, os, re, argparse, collections, json
ap = argparse.ArgumentParser()
ap.add_argument("--f8", action="append", required=True); ap.add_argument("--allow", required=True)
ap.add_argument("--delta", type=float, default=0.25); ap.add_argument("--common", type=float, default=0.5); ap.add_argument("--minf", type=int, default=3)
ap.add_argument("--group", type=int, default=8); ap.add_argument("--json", default=None)
a = ap.parse_args()
AL = open(a.allow, "rb").read()
core = [sum(1 << g for g in range(64) if AL[(p * 64 + g) * 8] & 1) for p in range(1024)]
F = []
for d in a.f8:
    for f in sorted(glob.glob(d + "/*.f8") + glob.glob(d + "/*/*.f8")):
        name = os.path.basename(f)[:-3]; cur = None
        for l in open(f):
            w = l.split()
            if not w: continue
            if w[0] == "fight":
                cur = dict(route=name, n=int(w[1]), stage=int(w[3]), chars=[int(x) for x in w[5:9]], g={}); F.append(cur)
            else:
                p = int(w[0]); m = int(w[3], 16) & ~core[p]
                if m: cur["g"][p] = m
def grp(x):
    m = re.match(r"c(\d+)$", x["route"]); return "g%d" % ((int(m[1]) - 1) // a.group) if m else x["route"]
for x in F: x["grp"] = grp(x); x["set"] = {(p, k) for p, m in x["g"].items() for k in range(64) if m >> k & 1}; x["fs"] = set(x["chars"])
def build(T):
    n = len(T); cnt = collections.Counter()
    for x in T: cnt.update(x["set"])
    C = {g for g, k in cnt.items() if k >= a.common * n}
    fc = collections.Counter(c for x in T for c in x["fs"]); sc = collections.Counter(x["stage"] for x in T)
    byc = collections.defaultdict(collections.Counter); byc_s = collections.defaultdict(collections.Counter)
    for x in T:
        for c in x["fs"]: byc[c].update(x["set"] - C)
        byc_s[x["stage"]].update(x["set"] - C)
    L = {}; S = {}
    for c, k in fc.items():
        if k < a.minf: L[c] = set(byc[c]); continue
        out = n - k
        L[c] = {g for g, v in byc[c].items() if v / k - ((cnt[g] - v) / out if out else 0) >= a.delta}
    for s, k in sc.items():
        out = n - k
        S[s] = {g for g, v in byc_s[s].items() if k >= 2 and v / k - ((cnt[g] - v) / out if out else 0) >= a.delta} if k >= 2 else set(byc_s[s])
    return C, L, S
def predict(lists, x):
    C, L, S = lists; P = set(C)
    for c in x["fs"]: P |= L.get(c, set())
    return P | S.get(x["stage"], set())


# ---- lane diskahead (RUNTIME 81): bundles. Sectors that are missed together (P(Y missed | X missed) >= THETA both ways in the training fights) are laid out side by side in a second disc file (ROMB.BIN) and one access reads the bundle.
# Held out fight: it pays one access per bundle it touches (and one per missed sector in no bundle) and reads all sectors of those bundles. Compared with one access a missed sector (the sector fill of RUNTIME 79.2).
import numpy as np
FIX, SEC = 1.62, 0.39
def sectors_of(M):
    return {3 * p + k // 32 for p, k in M}
def bundles_from(T, lists, th, minn, maxsz):
    Ms = [sectors_of(x["set"] - predict(lists, x)) for x in T]
    ids = {}; 
    for M in Ms:
        for s_ in M: ids.setdefault(s_, len(ids))
    A = np.zeros((len(Ms), len(ids)), dtype=np.float32)
    for r_, M in enumerate(Ms):
        for s_ in M: A[r_, ids[s_]] = 1
    C = A.T @ A; n = np.diag(C).copy(); inv = {v: k for k, v in ids.items()}
    P = C / np.maximum(n[:, None], 1)                     # P[x, y] = P(y | x)
    ok = (P >= th) & (P.T >= th) & (n[:, None] >= minn) & (n[None, :] >= minn); np.fill_diagonal(ok, False)
    assigned = {}; B = []
    for x in np.argsort(-n):
        if int(x) in assigned or n[x] < minn: continue
        mem = [int(x)] + [int(y) for y in np.nonzero(ok[x])[0] if int(y) not in assigned][:maxsz - 1]
        if len(mem) < 2: continue
        for m_ in mem: assigned[m_] = len(B)
        B.append([inv[m_] for m_ in mem])
    return {inv[k]: v for k, v in assigned.items()}, B
res = {}
TH = (0.7, 0.8, 0.9)
for gname in sorted({x["grp"] for x in F}):
    T = [x for x in F if x["grp"] != gname]; V = [x for x in F if x["grp"] == gname]; lists = build(T)
    for th in TH:
        asg, B = bundles_from(T, lists, th, 3, 8)
        for x in V:
            M = sectors_of(x["set"] - predict(lists, x)); touched = {asg[s_] for s_ in M if s_ in asg}; loose = [s_ for s_ in M if s_ not in asg]
            acc = len(touched) + len(loose); sec = sum(len(B[b]) for b in touched) + len(loose); need = len(M)
            kind = "scripts" if re.match(r"c\d+$", x["route"]) else ("boss" if x["route"] == "full1p_boss" else "recorded")
            d = res.setdefault((kind, th), [0, 0, 0, 0, 0, 0]); d[0] += need; d[1] += acc; d[2] += sec; d[3] += 1; d[4] += len(B); d[5] += sum(len(b) for b in B)
for kind in ("scripts", "recorded", "boss"):
    for th in TH:
        d = res.get((kind, th))
        if d: n_ = d[3]; print("%-9s theta %.1f: %5.1f missed sectors; one access a bundle: %5.1f accesses, %6.1f sectors read, %6.1f frames (one access a sector %6.1f); %d bundles of %.1f sectors on average (%d sectors)" % (kind, th, d[0] / n_, d[1] / n_, d[2] / n_, (FIX * d[1] + SEC * d[2]) / n_, (FIX + SEC) * d[0] / n_, d[4] / (len(set(x["grp"] for x in F))), d[5] / max(1, d[4]), d[5] / (len(set(x["grp"] for x in F)))))
