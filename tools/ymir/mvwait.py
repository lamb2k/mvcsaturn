#!/usr/bin/env python3
"""mvwait.py RUN... [--md]: the master's masked waits of the fight window, one row a run (lane nowait, RUNTIME 77; MODELLED-YMIR). Images with -DSAT_WLOG2 -DSAT_WLOG3.
Columns: waits, spins, mean spins a wait, spins that came before the slave took the request (it was in a picture when the request was made), that share, the waits that found the slave in a picture, game ticks a second W (mvgt).
Spins are the image's own wait loop counts (cycles a spin differ a little between images: 29 to 32 on the WLOG3 images), so compare spins, not seconds, between runs of one image."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvstall, mvgt, mvan
F = 477273.0
md = "--md" in sys.argv
runs = [a.rstrip("/") for a in sys.argv[1:] if not a.startswith("--")]
cols = ["run", "waits", "spins", "spins a wait", "before pick up", "share", "found slave busy", "gtick W"]
if md: print("| " + " | ".join(cols) + " |"); print("|" + " --- |" * len(cols))
for run in runs:
    wl = mvstall.dump(run, "sat_wlog"); wn = mvstall.dump(run, "sat_wlog_n"); w3 = mvstall.dump(run, "sat_wlog3")
    g, c = mvgt.readings(run)
    if not (wl and wn and w3 and "fight_start" in g): print(run, "no wait log"); continue
    vb0, vbe = g["fight_start"][0], g["end"][0]
    n = sp = pk = busy = bw = 0
    for i in range(min(wn[0], 512)):
        vb = wl[2 * i] >> 4
        if vb < vb0 or vb > vbe: continue
        n += 1; sp += wl[2 * i + 1]
        if w3[2 * i + 1] == 1: busy += 1; bw += 1; pk += min(w3[2 * i], wl[2 * i + 1])
    V, P = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    a = next(v for v in V if v["vb"] >= g["reset"][0]); b = next(v for v in V if v["vb"] >= g["end"][0])
    gw = 60.0 * (g["end"][1] - g["reset"][1]) / ((b["clkM"] - a["clkM"]) / F)
    row = [os.path.basename(run), n, sp, sp // max(1, n), pk, "%.1f%%" % (100.0 * pk / max(1, sp)), busy, "%.1f" % gw]
    print(("| " + " | ".join(str(x) for x in row) + " |") if md else row)
