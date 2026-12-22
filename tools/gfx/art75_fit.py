#!/usr/bin/env python3
"""art75 lane (2026-11-16): whole match cart fit for the built T5 art sets. MEASURED art rows (HOST, real encoder: the file sizes of art75_build.py build.json) plus MODELLED fixed rows from FIT-TRUTH.md.
Fixed rows (FIT-TRUTH, 4 KB cart pages): ROM core + frame cache 215, code 170 (split B), common art (MVT2 fight set) 91, stage 53, partners 31 (ESTIMATE). Common art and partners are scaled by the measured ratio of the new stream format to MVT2 on a full tile set
(resident set 12,867 tiles: MVT2 137 pages; partner scan set 23,258 tiles: MVT2 273.5 pages; art75_ratio.txt numbers below). Gating (intro, win, hyper groups out of the resident set): FIT-TRUTH -33 worst / -12 typical x 0.66 for shrunk groups (MODELLED, as mixed_fit.py).
usage: art75_fit.py DIR_MVT4 DIR_MVT5_LEFT DIR_MVT5_LA OUT.json"""
import sys, json
WORST = ["6", "2", "5", "1"]; TYP = ["12", "10", "3", "7"]
RATIO = {"MVT4": (129.5 / 137.0, 260.0 / 273.5), "MVT5 left": (118.5 / 137.0, 237.5 / 273.5), "MVT5 la": (107.0 / 137.0, 216.0 / 273.5)}   # (common art, partners) vs MVT2, HOST
GATE = {"worst": 33 * 0.66, "typical": 12 * 0.66}
out = {}
for (name, d) in zip(["MVT4", "MVT5 left", "MVT5 la"], sys.argv[1:4]):
    R = json.load(open(d + "/build.json")); rc, rp = RATIO[name]
    fixed = 215 + 170 + 91 * rc + 53 + 31 * rp
    row = {"fixed_rows": round(fixed, 1)}
    for lab, g in (("worst", WORST), ("typical", TYP)):
        f = sum(R[c]["pages_f"] for c in g); row[lab] = dict(fighters=f, gating=round(GATE[lab], 1), total=round(fixed + f - GATE[lab], 1), total_no_gating=round(fixed + f, 1), per={R[c]["label"]: R[c]["pages_f"] for c in g})
    out[name] = row; print(name, "fixed %.1f" % fixed, "worst %.1f (fighters %.1f) typical %.1f (fighters %.1f)  no gating worst %.1f" % (row["worst"]["total"], row["worst"]["fighters"], row["typical"]["total"], row["typical"]["fighters"], row["worst"]["total_no_gating"]))
json.dump(out, open(sys.argv[4], "w"), indent=1)
