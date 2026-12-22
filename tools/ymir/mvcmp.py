#!/usr/bin/env python3
"""Table of MODELLED-YMIR (mvan.py json) against MODELLED (dsim, jsonl of tools/decodeahead/dsim.c plus the per picture csv of cadcsv=) for the same route and recipe.
usage: mvcmp.py ROUTE YMIR_JSON DSIM_CAD_JSONL DSIM_CSV_DIR TAGPREFIX [margin]
 dsim columns: share of fight vblanks at 60 and at 30, late pictures in percent of the 30 mode slots, pictures a second (flips shown), mean picture work (build plus decode ahead, the cadence controller's cad_work)
 in percent of one tick (477,273 cycles), pictures with more work than a tick. The dsim rows of the fight window only (csv column gmode == 8)."""
import sys, json, csv, statistics

route, yj, dj, cdir, pref = sys.argv[1:6]
margin = sys.argv[6] if len(sys.argv) > 6 else "1.0"
F = 477273.0
y = json.load(open(yj))
rows = [json.loads(l) for l in open(dj)]
for tag in sorted({r["tag"] for r in rows}):
    if not tag.startswith(pref) or not tag.endswith("_m" + margin): continue
    r = next((r for r in rows if r["tag"] == tag and r["route"] == route), None)
    if not r: continue
    f = "%s/%s_%s.csv" % (cdir, tag, route)
    w = []
    try:
        for q in csv.DictReader(open(f)):
            if int(q["gmode"]) == 8 and int(q["hand"]) == 1: w.append(float(q["work"]))
    except OSError:
        pass
    fv = r["fight_vb"]
    print("dsim %-18s fight_vb %5d  at60 %5.1f%%  at30 %5.1f%%  late30 %5.2f%%  pics/s %5.1f  work %s  over-tick %s" % (
        tag, fv, 100.0 * r["vb60"] / fv, 100.0 * r["vb30"] / fv, 100.0 * r["miss30"] / max(1, r["hands30"] + r["miss30"]), 60.0 * r["changes"] / fv,
        ("%.1f%% of a tick (n %d)" % (100.0 * statistics.mean(w) / F, len(w))) if w else "n/a", ("%.1f%%" % (100.0 * sum(1 for x in w if x > F) / len(w))) if w else "n/a"))
c = y.get("cadence", {}); p = y.get("pictures", {}); m = y.get("master", {})
print("ymir %-18s vblanks %5d  at60 %5.1f%%  at30 %5.1f%%  late30 %5.2f%%  pics/s %5.1f  work %.1f%% of a tick (n %d)  over-tick %.1f%%" % (
    y.get("label", ""), y["vblanks"], c.get("share60_pct", 0), c.get("share30_pct", 0), c.get("late30_pct", 0), p.get("per_second", 0), p.get("work_pct_of_tick", 0), p.get("n", 0), p.get("work_over_tick_pct", 0)))
print("ymir master: tick %.1f%% handler %.1f%% idle %.1f%% of a frame, busy mean %.1f%% p90 %.1f%% max %.1f%%, vblanks over a frame %.1f%%, game ticks per 60 vblanks %.1f" % (
    100.0 * m["tick_mean"] / F, 100.0 * m["handler_mean"] / F, 100.0 * m["idle_mean"] / F, 100.0 * m["busy_mean"], 100.0 * m["busy_p90"], 100.0 * m["busy_max"], m["over_frame_pct"], y["tick_per_60_vblanks"]))
