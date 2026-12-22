#!/usr/bin/env python3
"""lane census2 (RUNTIME 72): special partner lists. The special partner roulette words of a fight (0xff40d8 P1, 0xff40da P2 or the CPU, 4 x index, 20 partners, RUNTIME 72 / ROUTES.md) are in the
fight header of the census files made with host_kernel.c BCF8 of lane census2 ("sp x y"). A partner list = the granules that fights with that partner on either side read far more often than fights without it
(P(g | partner) - P(g | not) >= delta), only granules that no fight without partner words (versus scripts of the old census, recorded routes) reads, so the list adds to the fighter and stage lists.
usage: partner_lists.py F8_DIR ALLOW [--delta 0.25] [--out DIR] [--eval]    (--eval: leave one ladder out, share of the held out ladder-only granules the list covers)  Label HOST."""
import sys, glob, os, re, argparse, collections
ap = argparse.ArgumentParser(); ap.add_argument("f8"); ap.add_argument("allow"); ap.add_argument("--delta", type=float, default=0.25); ap.add_argument("--out"); ap.add_argument("--eval", action="store_true")
a = ap.parse_args()
AL = open(a.allow, "rb").read(); core = [sum(1 << g for g in range(64) if AL[(p * 64 + g) * 8] & 1) for p in range(1024)]
NAMES = "LOU JUGGERNAUT MAGNETO PSYLOCKE CYCLOPS COLOSSUS UNKNOWN_SOLDIER TON_POOH ARTHUR SAKI MIECHELE_HEART THOR STORM ROGUE ICEMAN PURE_AND_FUR US_AGENT ANITA DEVILOT JUBILEE".split()
F = []
for f in sorted(glob.glob(a.f8 + "/*.f8")):
    name = os.path.basename(f)[:-3]
    for l in open(f):
        w = l.split()
        if w[0] == "fight":
            sp = {int(w[12]) // 4, int(w[13]) // 4} if len(w) > 13 and w[11] == "sp" else None
            F.append(dict(route=name, sp=sp, g=set()))
        else:
            p = int(w[0]); m = int(w[3], 16) & ~core[p]
            for k in range(64):
                if m >> k & 1: F[-1]["g"].add((p, k))
base = set().union(*[x["g"] for x in F if x["sp"] is None])
lad = [x for x in F if x["sp"] is not None]
print("fights with partner words %d (%d routes); granules read by fights without them %d" % (len(lad), len({x["route"] for x in lad}), len(base)))
def build(T):
    n = len(T); L = {}
    for v in range(20):
        inn = [x for x in T if v in x["sp"]]; k = len(inn); out = n - k
        if not k: L[v] = set(); continue
        by = collections.Counter(); cnt = collections.Counter()
        for x in T: cnt.update(x["g"] - base)
        for x in inn: by.update(x["g"] - base)
        L[v] = {g for g, c in by.items() if k < 3 or c / k - ((cnt[g] - c) / out if out else 0) >= a.delta}
    return L
if a.eval:
    tot = cov = 0; sz = []; routes = sorted({x["route"] for x in lad})
    for r in routes:
        L = build([x for x in lad if x["route"] != r])
        for x in lad:
            if x["route"] != r: continue
            nv = x["g"] - base; tot += len(nv); P = set().union(*[L[v] for v in x["sp"]]); cov += len(nv & P); sz.append(len(P))
    print("held out (leave one ladder out), delta %.2f: ladder-only granules %d, covered by the two partner lists of the fight %d (%.1f percent), mean list %.0f granules (%.1f pages)" % (a.delta, tot, cov, 100 * cov / tot, sum(sz) / len(sz), sum(sz) / len(sz) * 64 / 4096))
if a.out:
    os.makedirs(a.out, exist_ok=True); L = build(lad)
    for v in range(20):
        by = collections.defaultdict(int)
        for p, k in L[v]: by[p] |= 1 << k
        with open("%s/partner_%02d.txt" % (a.out, v), "w") as fo:
            fo.write("# piece granule_mask_hex (64 bit, bit k = 64 byte granule k of the piece), %d granules; special partner %s (roulette word 0xff40d8/da = 4 x %d), fights with the partner %d\n" % (len(L[v]), NAMES[v], v, sum(1 for x in lad if v in x["sp"])))
            for p in sorted(by): fo.write("%d %x\n" % (p, by[p]))
    print("written", a.out, "sizes (granules):", [len(L[v]) for v in range(20)])
