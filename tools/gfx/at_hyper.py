#!/usr/bin/env python3
"""arttier lane (MEASURED, MAME): from a hunt log and plan, find which commands are hypers (the team meter level byte +0x274 drops within 120 frames of the last button)
and which (category, animation) the on-point struct enters at once. Writes <name>.hypers.json: per segment (0 = first pick on point, 1 = second pick) the id, a chosen
command per distinct first (category, animation), and every attempt with its entries.  Usage: at_hyper.py <log> <plan.json> <out.json>"""
import sys, json, collections
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import at_an
S, G, Lb = at_an.load(sys.argv[1]); plan = json.load(open(sys.argv[2]))
A = plan["attempts"]
tag_a = next(a for a in A if a["name"] == "tag_a")
res = {0: [], 1: []}
def at(seq, f):   # last state at or before f
    cur = None
    for x in seq:
        if x[0] <= f: cur = x
        else: break
    return cur
for a in A:
    if a["name"].startswith("tag"): continue
    seg = 0 if a["t_start"] < tag_a["t_start"] else 1
    k = 0 if seg == 0 else 2
    tb = a["t_button"]
    before = at(S[k], tb - 1)
    lv0 = before[5] if before else 0
    cur = [x for x in S[k] if tb <= x[0] < tb + 270]
    lvmin = min([x[5] for x in cur] + [lv0])
    ents = []
    for f, c, an, cursor, fp, lv, i in cur:
        if (c // 2, an // 2) not in [(e[1], e[2]) for e in ents]: ents.append((f - tb, c // 2, an // 2))
    ids = [x[6] for x in S[k] if tb - 200 < x[0] < tb + 200]
    a2 = dict(a); a2.update(seg=seg, k=k, hyper=lvmin < lv0, lv=[lv0, lvmin], entries=ents[:12], id=ids[0] // 2 if ids else None)
    res[seg].append(a2)
out = {}
for seg in (0, 1):
    hyp = [a for a in res[seg] if a["hyper"] and a.get("mot")]
    chosen = {}
    cc = collections.Counter(c for a in hyp for c in set(e[1] for e in a["entries"] if 0 <= e[0] <= 30))
    hcat = {c for c, n in cc.items() if n >= 0.6 * max(1, len(hyp)) and c not in (0, 1, 3)}
    for a in hyp:
        first = next(((c, an) for d, c, an in a["entries"] if 0 <= d <= 30 and c in hcat), None)
        if first is None: continue
        key = first
        pref = (a["air"], len(a["mot"]), a["btn"] != "PP12")
        if key not in chosen or pref < chosen[key][0]: chosen[key] = (pref, a)
    out[seg] = dict(hyper_cats=sorted(hcat), id=next((a["id"] for a in res[seg] if a["id"] is not None), None), hypers=[dict(first=list(k), name=v[1]["name"], mot=v[1]["mot"], btn=v[1]["btn"], air=v[1]["air"],
                    entries=v[1]["entries"]) for k, v in sorted(chosen.items())], attempts=res[seg])
    print("segment", seg, "id", out[seg]["id"], "hyper attempts", len(hyp), "distinct first anims", len(chosen))
    for k, v in sorted(chosen.items()): print("  first %d.%d  %-16s entries %s" % (k[0], k[1], v[1]["name"], " ".join("%d.%d@%d" % (c, an, d) for d, c, an in v[1]["entries"][:8])))
json.dump(out, open(sys.argv[3], "w"), indent=1)
