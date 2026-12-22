#!/usr/bin/env python3
"""lane romclass (98): aggregate the MAME ROM read site census (rc_tap.lua, one folder per route) against a lift (rc_lift.py json) and the census list romsites.txt.
usage: rc_agg.py LIFT.json ROMSITES.txt OUTDIR TAPDIR [TAPDIR ...]
Writes OUTDIR/newsites.txt (hex, one a line: lifted instructions that read ROM in some route and are plain reads in the lift, i.e. not in romsites.txt and not covered by rom_taint),
OUTDIR/summary.txt (categories, per route counts, which routes bring the new sites), OUTDIR/newsites_fn.txt (site, function entry, routes, reads, first and last ROM address read).
Evidence tool; outputs stay outside git (game derived addresses)."""
import collections
import json
import pathlib
import sys

L = json.load(open(sys.argv[1]))
lifted, rdf, fn = set(L["lifted"]), set(L["rdf"]), {int(k): v for k, v in L["fn"].items()}
listed = {int(l, 16) for l in open(sys.argv[2]) if l.strip()}
out = pathlib.Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
tr = [pathlib.Path(d) for d in sys.argv[4:]]
S = {}   # site -> [reads, lo, hi, set(routes)]
per = {}
for d in tr:
    f = d / "sites.txt"
    if not f.exists():
        continue
    per[d.name] = set()
    for l in f.read_text().split("\n"):
        w = l.split()
        if len(w) < 6:
            continue
        a, n, first, lo, hi = int(w[0], 16), int(w[1]), int(w[2], 16), int(w[3], 16), int(w[4], 16)
        per[d.name].add(a)
        r = S.setdefault(a, [0, lo, hi, set()])
        r[0] += n
        r[1] = min(r[1], lo)
        r[2] = max(r[2], hi)
        r[3].add(d.name)
cat = collections.Counter()
new = {}
for a, r in S.items():
    if a not in lifted:
        cat["native (not lifted)"] += 1
    elif a in rdf:
        cat["lifted, ROM aware (list or rom_taint)"] += 1
        if a not in listed:
            cat["  of which rom_taint only (not in romsites.txt)"] += 1
    else:
        cat["lifted, PLAIN read (census unseen, taint missed)"] += 1
        new[a] = r
lines = ["routes %d, ROM read sites %d" % (len(per), len(S))]
lines += ["%-60s %d" % (k, v) for k, v in sorted(cat.items())]
lines.append("romsites.txt sites %d, of them seen by this census %d" % (len(listed), sum(1 for a in listed if a in S)))
lines.append("new sites %d in %d functions" % (len(new), len({fn.get(a) for a in new})))
seen = set()
lines.append("route: sites, new sites it brings that no earlier route had (order of the census)")
for n, ss in per.items():
    nn = {a for a in ss if a in new}
    lines.append("%-14s %5d  %3d new, %3d first" % (n, len(ss), len(nn), len(nn - seen)))
    seen |= nn
(out / "summary.txt").write_text("\n".join(lines) + "\n")
(out / "newsites.txt").write_text("".join("%x\n" % a for a in sorted(new)))
(out / "newsites_fn.txt").write_text("".join("%x f_%x routes=%d reads=%d rom=%x..%x\n" % (a, fn.get(a) or 0, len(r[3]), r[0], r[1], r[2]) for a, r in sorted(new.items())))
print("\n".join(lines[:9]))
