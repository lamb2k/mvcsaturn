import sys, collections
import os
sys.path.insert(0, os.environ["AGGC_DIR"])   # the folder with aggc.py (lane spikes), which imports agg2.py of lane slavecost
from aggc import load
def pr(d, m):
    w = load("sim/%sW_%s.jsonl" % (d, m)); p = load("sim/%sP_%s.jsonl" % (d, m)); out = {}
    for k, src in (("WORST4", w), ("G25", p), ("LAB", p)):
        x = src[k]; vb = x["fight_vb"]; mins = vb / 3600.0; h30 = x["hands30"] + x["miss30"]
        out[k] = dict(vb=vb, routes=x["routes"], p60=100.0 * x["vb60"] / vb, late=100.0 * x["miss30"] / max(1, h30), latemin=x["miss30"] / mins, hitch=(x["hitch60"] + x["hitch30"]) / mins, rate=60.0 * x["changes"] / vb, sw=(x["to30"] + x["to60"]) / mins)
    return out
for m in ("1.0", "2.0"):
    print("margin", m)
    for d in ("old", "new"):
        o = pr(d, m)
        print("  %-3s " % d + " | ".join("%s: 60 %5.1f%%  late30 %5.2f%% (%4.1f/min)  hitches/min %5.1f  pics/s %4.1f" % (k, o[k]["p60"], o[k]["late"], o[k]["latemin"], o[k]["hitch"], o[k]["rate"]) for k in ("WORST4", "G25", "LAB")))
    print("  routes", {k: pr("old", m)[k]["routes"] for k in ("WORST4", "G25", "LAB")}, "vblanks", {k: pr("old", m)[k]["vb"] for k in ("WORST4", "G25", "LAB")})
