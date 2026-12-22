#!/usr/bin/env python3
"""arttier lane: read an at_tap.lua log and the plan json; per attempt list the (struct, category, animation) entered, the level change, and the first frames.
Usage: at_an.py <log> <plan.json>   (prints one line per attempt)"""
import sys, json, collections
def load(log):
    S = collections.defaultdict(list); H = []; G = []; O = []; Lb = []
    for l in open(log):
        t = l.split()
        if not t: continue
        if t[0] == "S": S[int(t[2])].append((int(t[1]), int(t[3]), int(t[4]), int(t[5], 16), int(t[6], 16), int(t[7]), int(t[8], 16)))
        elif t[0] == "G": G.append((int(t[1]), int(t[2], 16), int(t[3], 16), [int(x, 16) for x in t[4:8]]))
        elif t[0] == "L": Lb.append((int(t[1]), t[2]))
    return S, G, Lb
if __name__ == "__main__":
    S, G, Lb = load(sys.argv[1]); plan = json.load(open(sys.argv[2]))
    for a in plan["attempts"]:
        t0, t1 = a["t_start"], a["t_end"]
        res = []
        for k in range(4):
            seq = [(f, c, an, lv) for f, c, an, cur, fp, lv, i in S[k] if t0 <= f < t1]
            cats = collections.OrderedDict()
            for f, c, an, lv in seq:
                if (c, an) not in cats and not (c == 0 and an == 0): cats[(c, an)] = f - a["t_button"]
            lv = [lv for f, c, an, lv in seq]
            if cats or (lv and min(lv) != max(lv)):
                res.append("k%d %s lv%s" % (k, " ".join("%d.%d@%d" % (c // 2, an // 2, d) for (c, an), d in list(cats.items())[:8]), (str(lv[0]) + ">" + str(min(lv))) if lv and lv[0] != min(lv) else ""))
        print("%-22s %s" % (a["name"], " | ".join(res)))
