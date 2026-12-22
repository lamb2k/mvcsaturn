#!/usr/bin/env python3
"""runsum.py RUNDIR... : one row per Ymir run (lane coldcode, RUNTIME 66; MODELLED-YMIR), window = 300 vblanks into the fight to the end, as mvan.py.
ticks/s = 60 / mean frames a tick (mvsum.py), frames a tick p90 / p99 from the master's interval between vblank probe lines (mvtail.py),
tick cycles = the master's game tick cycles a vblank (mvan.py 't'): mean over the ticks under 1.5 frames (no stall), p50, p90; ifill = master tick instruction fill cycles a vblank by region.
fatal / opx_miss / ROM demand loads from the run's .out file."""
import json, os, re, sys, ast, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../ymir")
import mvan
F = 477273.0
def pct(a, q):
    a = sorted(a); return a[min(len(a) - 1, int(q * len(a)))] if a else 0
def work(run):
    """class 0 (master game tick) cycles a vblank of the profile window: total, in lifted game code (f_xxxx), and without the ROM piece demand wait (mvc_romz and friends)"""
    L = []
    for l in open(run + "/nm.txt"):
        p = l.split()
        if len(p) == 3 and p[1] in "tT":
            try: L.append((int(p[0], 16), p[2]))
            except ValueError: pass
    L.sort(); A = [a for a, _ in L]
    tot = g = wait = gi = 0.0
    for l in open(run + "/hwprof_run.txt", errors="ignore"):
        if l.startswith("P 0 "):
            _, c, a, e, pen = l.split(); i = bisect.bisect(A, int(a, 16)) - 1; n = L[i][1] if i >= 0 else "?"
            cy = int(e) * 1.06 + int(pen); tot += cy
            if re.search(r"_f_[0-9a-f]+$", n): g += cy; gi += int(e)
            if re.search(r"_mvc_romz|_rom_(fetch|finish|issue|drain|pick)", n): wait += cy
    return tot, g, wait, gi
def row(run):
    run = run.rstrip("/\\")
    V, _ = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    i8 = next((i for i, v in enumerate(V) if v["mode"] == 8), None)
    W = V[i8 + 300:]
    iv = [(W[k + 1]["clkM"] - W[k]["clkM"]) / F for k in range(len(W) - 1) if W[k + 1]["clkM"] > W[k]["clkM"]]
    t = [W[k + 1]["t"] - W[k]["t"] for k in range(len(W) - 1) if W[k + 1]["t"] >= W[k]["t"] and W[k + 1]["h"] >= W[k]["h"]]
    nostall = [x for x in t if x < 1.5 * F]
    out = open(run + ".out", errors="ignore").read().splitlines()
    dbg = [l for l in out if "sat_dbg" in l and "stage=1 " in l]
    fat = re.search(r"fatal=(\w+)", dbg[-1]).group(1) if dbg else "?"
    om = re.search(r"opx_miss=(\d+)", dbg[-1]).group(1) if dbg else "?"
    def arr(tag):
        r = None
        for l in out:
            if (" " + tag + " [") in l: r = ast.literal_eval(l.split(tag, 1)[1].strip())
        return r
    r0, r1 = arr("sat_romd_at_reset"), arr("sat_romd")
    dem = (r1[1] - r0[1]) if r0 and r1 else -1
    an = json.load(open(run + "/an.json")) if os.path.exists(run + "/an.json") else None
    fl = an["stalls_cycles"]["master_tick"]["ifill"] if an else {}; n = an["vblanks"] if an else 1
    mean_iv = sum(iv) / len(iv)
    try: wt, wg, ww, wi = work(run)
    except OSError: wt = wg = ww = wi = 0.0
    return dict(run=os.path.basename(run), vbl=len(W), tps=60 / mean_iv, p50=pct(iv, .5), p90=pct(iv, .9), p99=pct(iv, .99), tick_mean_nostall=sum(nostall) / len(nostall), tick_p50=pct(t, .5), tick_p90=pct(t, .9),
                nstall=sum(1 for x in iv if x > 2.5), dem=dem, fatal=fat, opx=om, hw=fl.get("hw", 0) / n, lw=fl.get("lw", 0) / n, cart=fl.get("cart", 0) / n,
                cpi=wg / max(wi, 1), m0=wt / n, m0g=wg / n, m0nw=(wt - ww) / n, pics=an["pictures"]["per_second"] if an else 0, late30=an["cadence"]["late30_pct"] if an else 0)
if __name__ == "__main__":
    print("%-16s %5s %5s %5s %5s | %8s %8s %8s | %5s %5s | %6s %6s %6s | %5s %5s %5s | fatal opx_miss" % ("run", "t/s", "p50", "p90", "p99", "m0 cyc", "m0 game", "game CPI", "stall", "dem", "ifill hw", "lw", "cart", "pic/s", "late%", "vbl"))
    for r in sys.argv[1:]:
        d = row(r)
        print("%-16s %5.1f %5.2f %5.2f %5.2f | %8.0f %8.0f %8.3f | %5d %5d | %6.0f %6.0f %6.0f | %5.1f %5.1f %5d | %s %s" % (d["run"], d["tps"], d["p50"], d["p90"], d["p99"], d["m0"], d["m0g"], d["cpi"], d["nstall"], d["dem"], d["hw"], d["lw"], d["cart"], d["pics"], d["late30"], d["vbl"], d["fatal"], d["opx"]))
