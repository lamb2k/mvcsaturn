#!/usr/bin/env python3
"""mvpicsagg.py ROUTE=RUN,RUN,RUN ...: the class table of lane pics over several runs (boot delays) of each route: mean cycles a picture of each class (thousands) with the spread (min to max),
share of the picture, and the pictures over 2 frames. Reads the sat_sprof dumps (mvpicsprof.py method B). MODELLED-YMIR.
usage: mvpicsagg.py k01=RUNA,RUNB,RUNC h1=... kw=... [--md]"""
import sys, os, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvpicsprof as m
import mvpics

FRT = 128.0


def agg(runs):
    Bs = [m.readB(r) for r in runs]
    n = len(Bs)
    per = {}
    for c in m.CLS:
        v = [b["tot"][c] * FRT / b["pics"] / 1000.0 for b in Bs]
        per[c] = (statistics.mean(v), min(v), max(v))
    long_share = [sum(x["n"] for x in b["bins"][4:]) / b["pics"] for b in Bs]
    long_cls = {}
    for c in m.CLS[:-1]:
        v = []
        for b in Bs:
            lt = sum(x["total"] for x in b["bins"][4:]) or 1
            v.append(sum(x[c] for x in b["bins"][4:]) / lt)
        long_cls[c] = statistics.mean(v)
    gap = [(b["ipoll"] + b["ipf"] + b["ild"]) * FRT / (b["frames"] * 477273.0) for b in Bs]
    pic = [b["tot"]["total"] * FRT / (b["frames"] * 477273.0) for b in Bs]
    return per, long_share, long_cls, pic, gap


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    for a in args:
        route, rs = a.split("=")
        runs = rs.split(",")
        per, ls, lc, pic, gap = agg(runs)
        print("%s (%d runs: %s)" % (route, len(runs), ", ".join(os.path.basename(r) for r in runs)))
        print("  class     k cycles a picture (mean, min to max)   share of picture")
        for c in m.CLS:
            mean, lo, hi = per[c]
            print("  %-8s %7.1f  (%6.1f to %6.1f)  %5.1f%%" % (c, mean, lo, hi, 100.0 * mean / per["total"][0]))
        print("  pictures over 2 frames: %.1f%% (min %.1f, max %.1f); their time by class: %s" % (100 * statistics.mean(ls), 100 * min(ls), 100 * max(ls), ", ".join("%s %.0f%%" % (c, 100 * lc[c]) for c in m.CLS[:-1] if lc[c] >= 0.03)))
        print("  slave busy: pictures %.0f%% of the window (waits at the frame change and the VDP1 included), idle loop services (ovl poll, prefetch, load) %.0f%%" % (100 * statistics.mean(pic), 100 * statistics.mean(gap)))
        t = [r.rstrip('/') for r in runs]
        for r in t:
            o = mvpics.analyse(r)
            if o: print("  %s: ticks %.1f a second, PIC %.1f, misses %d, picture time mean %.2f p90 %.2f p99 %.2f frames, over 2 frames %.0f%%" % (os.path.basename(r), o["ticks_s"], o["PIC"], o["cad_miss"]["miss30"], o["build"]["mean"], o["build"]["p90"], o["build"]["p99"], 100 * o["build"]["over2"]))
