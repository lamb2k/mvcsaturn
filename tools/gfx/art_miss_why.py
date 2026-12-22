"""lane artload (100): art_miss_why.py RUNDIR... (a Yaba run folder written by ys.py: index.json, events.json, missing_tiles.txt, first_seen.txt): per Yaba run: picks, stage, files loaded (events kind 5) and in flight at the first sight of each missing code, holders of every missing code (exact: tile slot present). A missing code held by a file that was loaded would be load timing; a code held by a file that no plan asks for, or by no file, is a hole of the art files."""
import json, sys, pathlib, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mx_holders as cov
from collections import Counter, defaultdict
reg_ci = [11, 9, 13, 15, 10, 16, 14, 7, 12, 2, 6, 3, 5, 1, 4, 0, 8, 17, 21, 30, 31, 32, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 33] + list(range(60, 83))
def mx(reg): return "MX%02d" % reg_ci[reg] if reg < len(reg_ci) else "reg%d" % reg
for d in sys.argv[1:]:
    d = pathlib.Path(d)
    try:
        ix = json.load(open(d / "index.json")); ev = json.load(open(d / "events.json"))
    except Exception as e:
        print(d, "no index/events", e); continue
    last = ix[-1]
    miss = [l.split() for l in open(d / "missing_tiles.txt") if l.strip()]
    codes = [int(b, 16) for a, b in miss]
    fs = {}
    if (d / "first_seen.txt").exists():
        for l in open(d / "first_seen.txt"):
            p = l.split()
            if len(p) >= 3: fs[int(p[1], 16)] = int(p[2].split("=")[1])
    loaded = [(e[0], mx(e[2] & 0xffff)) for e in ev if e[1] == 5]
    f8 = next((r["gf"] for r in ix if r["mode"] == 8), None)
    hold = Counter(); first = defaultdict(list)
    for c in codes:
        h = tuple(cov.holders(c)); hold[h] += 1
        if c in fs: first[h].append(fs[c])
    print(d.name, "picks", last["picks"], "stage", last["stage"], "fight gf", f8, "last gf", last["gf"], "missing", len(codes))
    print("   loaded", " ".join("%s@%d" % (m, g) for g, m in loaded if m not in ("MX30", "MX31", "MX32")))
    refused = [(e[0], mx(e[2] & 0xffff), e[1]) for e in ev if e[1] in (6, 7, 10, 11)]
    if refused: print("   refused/wait/fail", refused)
    for h, n in hold.most_common(5):
        fl = sorted(first.get(h, []))
        print("   %4d codes held by %s  first seen gf %s" % (n, h, (fl[0], fl[-1]) if fl else "?"))
