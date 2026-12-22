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

# ---- lane diskahead (RUNTIME 81): what one disc ACCESS buys. ROMD.BIN sector of granule k of piece p = 3 p + k // 32 (the third sector of a piece holds its 64 byte tail).
# Cost model (MODELLED-YMIR, CD 2x; Ymir's CD block seeks a fixed 5 drive ticks per Play, a tick = 0.4 frame): access = FIX + SEC * sectors, FIX 1.43 + SEC 0.40 = the measured 1.83 frames of one sector.
FIX, SEC = 1.43, 0.40
def sectors_of(M):
    return {3 * p + k // 32 for p, k in M}
def pol_run16(M):   # the current fill: one access per missed run of 16 granules, one sector each
    r = {(p, k // 16) for p, k in M}; return len(r), len(r), len(r) * 1.0
def pol_win(W):     # one access per aligned window of W sectors of the disc, all W sectors read (retained if keep)
    def f(M):
        S = sectors_of(M); w = {s // W for s in S}; return len(w), len(w) * W, len(w) * W * 2.0
    return f
def pol_sec(M):
    S = sectors_of(M); return len(S), len(S), len(S) * 2.0
def pol_piece(M):   # one access per piece: its two data sectors
    P = {p for p, k in M}; return len(P), 2 * len(P), len(P) * 4.0
def pol_adj(M):     # one access per run of adjacent missed sectors (what a perfect clustered layout of the misses gives)
    S = sorted(sectors_of(M)); n = 0; prev = -9
    for s in S:
        if s - prev > 1: n += 1
        prev = s
    return n, len(S), len(S) * 2.0
def pol_gap(G):     # one access per group of missed sectors with gaps up to G sectors (the gap sectors are read too)
    def f(M):
        S = sorted(sectors_of(M)); n = 0; tot = 0; prev = None
        for s in S:
            if prev is None or s - prev > G + 1: n += 1; tot += 1
            else: tot += s - prev
            prev = s
        return n, tot, tot * 2.0
    return f
POL = [("run16 (now)", pol_run16), ("sector", pol_sec), ("piece(2)", pol_piece), ("win2", pol_win(2)), ("win4", pol_win(4)), ("win8", pol_win(8)), ("win16", pol_win(16)), ("adjacent", pol_adj), ("gap2", pol_gap(2)), ("gap6", pol_gap(6)), ("gap16", pol_gap(16))]
agg = {}
for gname in sorted({x["grp"] for x in F}):
    T = [x for x in F if x["grp"] != gname]; V = [x for x in F if x["grp"] == gname]; lists = build(T)
    for x in V:
        M = x["set"] - predict(lists, x)
        kind = "scripts" if re.match(r"c\d+$", x["route"]) else ("boss" if x["route"] == "full1p_boss" else "recorded")
        for name, f in POL:
            n, sec, kb = f(M); d = agg.setdefault((kind, name), [0, 0, 0, 0.0, 0]); d[0] += n; d[1] += sec; d[2] += kb; d[3] += FIX * n + SEC * sec; d[4] += 1
for kind in ("scripts", "recorded", "boss"):
    print("%s (delta %.2f, held out): per fight mean accesses / sectors read / KB if kept / modelled frames" % (kind, a.delta))
    for name, _ in POL:
        d = agg.get((kind, name))
        if d: print("  %-12s %6.1f %6.1f %7.1f %7.1f" % (name, d[0] / d[4], d[1] / d[4], d[2] / d[4], d[3] / d[4]))
