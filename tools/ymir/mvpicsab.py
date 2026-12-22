#!/usr/bin/env python3
"""mvpicsab.py ROUTE ARM=RUN,RUN,RUN [ARM=RUN,...] ... : A/B table of benchmark runs (same fight, boot delays) for lane pics. MODELLED-YMIR.
Per arm: game ticks a second W (mvgt), PIC W, slot misses in W (the controller's miss30 + miss60), pictures over 2 frames, picture time mean / p90 (frames), slave busy share of the window
(the slave's cycles minus its idle spin, from hwprof when present), mean of the runs with min to max. First arm is the control; the fight hashes of every run are compared with the control's
(tools/ymir/mvbench.py --hash) and the table says if one differs.
usage: mvpicsab.py k01 b0=RUN,RUN,RUN b1=RUN,RUN,RUN ..."""
import sys, os, statistics, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvpics, mvgt, mvan

F = 477273.0


def one(run):
    run = run.rstrip("/")
    o = mvpics.analyse(run)
    g, _ = mvgt.readings(run)
    V, _ = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    a, b = g["reset"], g["end"]
    w = [v for v in V if a[0] <= v["vb"] < b[0]]
    frames = (w[-1]["clkM"] - w[0]["clkM"]) / F
    gt = 60.0 * (b[1] - a[1]) / frames
    sl = (w[-1]["s"] - w[0]["s"]) if "s" in w[0] else 0
    return dict(gt=gt, pic=o["PIC"], miss=o["cad_miss"]["miss30"] + o["cad_miss"]["miss60"], over2=o["build"]["over2"] * 100, mean=o["build"]["mean"], p90=o["build"]["p90"], slot=o["slots"]["n"], pics=o["pictures"])


def ms(v, f="%.1f"):
    return (f + " (" + f + " to " + f + ")") % (statistics.mean(v), min(v), max(v))


if __name__ == "__main__":
    route = sys.argv[1]
    arms = [a.split("=") for a in sys.argv[2:]]
    ctl = None
    print("route %s" % route)
    print("| arm | ticks a second W | PIC W | slot misses in W | pictures over 2 frames % | picture time mean frames | p90 frames |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    base = None
    for name, rs in arms:
        runs = rs.split(",")
        R = [one(r) for r in runs]
        row = {k: [x[k] for x in R] for k in R[0]}
        if base is None: base = row
        print("| %s | %s | %s | %s | %s | %s | %s |" % (name, ms(row["gt"]), ms(row["pic"]), ms(row["miss"], "%.0f"), ms(row["over2"]), ms(row["mean"], "%.2f"), ms(row["p90"], "%.2f")))
        if row is not base:
            print("|  delta vs control | %+.1f | %+.1f | %+.0f | %+.1f | %+.2f | %+.2f |" % tuple(statistics.mean(row[k]) - statistics.mean(base[k]) for k in ("gt", "pic", "miss", "over2", "mean", "p90")))
    # same fight check
    allruns = [r for _, rs in arms for r in rs.split(",")]
    out = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "mvbench.py"), "--hash"] + allruns, capture_output=True, text=True).stdout
    print("same fight check (mvbench --hash):", "; ".join(l.strip() for l in out.splitlines() if " vs " in l or "differ" in l.lower() or "equal" in l.lower())[:600] or out[-300:])
