#!/usr/bin/env python3
"""mvgrid.py RUN...: what a picture every second REAL vblank would look like (lane pics, docs/notes/lanes/101-pics.md; MODELLED-YMIR arithmetic on the run's own V lines, nothing built).
The cadence controller hands over at every second game tick (flip). When the game runs under 60 ticks a second that gives under 30 pictures a second. The alternative hands over the newest
finished game state at every second real vblank (30 a second, whatever the tick rate). From the run's V lines (one a game tick, with the master clock) this lists, for a grid of one slot every
2 frames over the window W: how many game ticks the shown state moves on since the last picture (0 = the same state again, a repeated picture; 1; 2; 3 or more = ticks never shown)."""
import sys, os, bisect, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan, mvgt
F = 477273.0


def grid(run):
    run = run.rstrip("/")
    V, _ = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    g, _ = mvgt.readings(run)
    a, b = g["reset"][0], g["end"][0]
    W = [v for v in V if a <= v["vb"] < b]
    t = [v["clkM"] for v in W]; gf = [v["gf"] for v in W]
    t0, t1 = t[0], t[-1]
    out = collections.Counter(); n = 0; prev = None
    s = t0
    while s <= t1:
        i = bisect.bisect_right(t, s) - 1
        cur = gf[i]
        if prev is not None: out[min(cur - prev, 3)] += 1; n += 1
        prev = cur; s += 2 * F
    secs = (t1 - t0) / F / 60.0
    tk = (gf[-1] - gf[0]) / secs
    return dict(run=os.path.basename(run), ticks_s=tk, pics_s=n / secs, d=dict(out), n=n)


if __name__ == "__main__":
    for r in sys.argv[1:]:
        o = grid(r); n = o["n"]
        print("%s: %.1f ticks a second, grid pictures %.1f a second; ticks moved on per picture: " % (o["run"], o["ticks_s"], o["pics_s"]) + ", ".join("%s%s: %.0f%%" % (k, "+" if k == 3 else "", 100.0 * o["d"].get(k, 0) / n) for k in (0, 1, 2, 3)) + "  (0 = repeated picture, 3+ = ticks never shown)")
