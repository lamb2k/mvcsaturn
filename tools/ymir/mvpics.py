#!/usr/bin/env python3
"""mvpics.py RUN... [--json F]: the slave's pictures in the window W of a Ymir run (lane pics, docs/notes/lanes/101-pics.md; MODELLED-YMIR, a lower bound for a console).

Per picture, from mv.log alone (no image change): the hand-off (the V line where the hand-off counter moved says the handler of the vblank before it handed the picture over),
the slave's start and end (P line: the slave clock at the write of ticks_last, minus ticks x 128 cycles for the start), and the vblank at which VDP1 showed it (V line where
v1_shown moved). Everything in slave clock units, against the slave clock of the V lines.

Tables:
 1. picture time (start to end of draw(), which includes its waits: the VDP1 end flag, the master's handler, the frame change): mean, p50, p90, p99, shares over 1 and 2 frames.
 2. hand-off slots. In 30 mode a slot is every second vblank after the last hand-off, in 60 mode every vblank (cadence.h). A slot is HANDED, or a MISS (the slave still in the picture: the
    controller's own miss60/miss30 counters, checked against the P lines), or NO STATE (no game interrupt was delivered since the last vblank, so the master had no new picture to hand over).
 3. shown lag: vblanks from the hand-off to the one that shows the picture; late = more than 2 in 30 mode, more than 1 in 60 mode.
 4. slot cause for pictures that missed: hand-off to start (slave idle at the hand-off?), picture time, end to shown.
Window W = the vblanks of mvgt's W (the reading `reset` to `end` of run.log)."""
import sys, os, re, json, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan, mvgt

F = 477273.0
FRT = 128.0


def pct(a, q):
    a = sorted(a)
    return a[min(len(a) - 1, int(q * len(a)))] if a else 0.0


def analyse(run):
    run = run.rstrip("/")
    V, P = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    g, _ = mvgt.readings(run)
    if not {"reset", "end"} <= set(g): return None
    a_vb, b_vb = g["reset"][0], g["end"][0]
    P = [p for p in P if p["k"] == "P"]
    # window V lines
    wi = [i for i, v in enumerate(V) if a_vb <= v["vb"] < b_vb]
    if len(wi) < 100: return None
    i0, i1 = wi[0], wi[-1]
    Vw = V[i0:i1 + 1]
    nv = len(Vw)
    # pictures: P lines whose end clock lies in the window (slave clock)
    t_lo, t_hi = V[i0]["clkS"], V[i1]["clkS"]
    pics = [p for p in P if t_lo <= p["clkS"] <= t_hi]
    # hand-off vblank of picture with draws counter n: first V line with handed >= n; the flip was in the handler of the V line before it
    out = {"run": os.path.basename(run), "ticks": nv, "pictures": len(pics)}
    frames = (V[i1]["clkM"] - V[i0]["clkM"]) / F          # real frames (60 Hz) of the window; a V line is one game tick, not one real vblank
    secs = frames / 60.0
    out["secs"] = secs; out["ticks_s"] = (V[i1]["gf"] - V[i0]["gf"]) / secs
    out["PIC"] = len(pics) / secs
    # mode share
    out["share30"] = sum(1 for v in Vw if v.get("cad_mode") == 1) / nv
    # picture times
    dur = []; rec = []
    j = i0
    for p in pics:
        n = p["draws"]
        end = p["clkS"]; tk = p["ticks"]
        start = end - tk * FRT
        # hand-off V line index: first index with handed >= n, from i0-5
        k = max(i0 - 6, 0)
        while k < len(V) and V[k]["handed"] < n: k += 1
        if k >= len(V): continue
        hv = k - 1                                  # the handler that flipped
        if hv < 0: continue
        # shown: first V line with shown counter (serial) reaching the picture's plot serial; serial = n - off, off from the V line of hv (draws - started at hand-off + 1 is in flight)
        rec.append(dict(n=n, hv=hv, start=start, end=end, tk=tk, mode=V[hv].get("cad_mode", 0)))
    ph = {"hand_to_start": [], "build": []}
    out["abandoned_in_window"] = Vw[-1]["abandoned"] - Vw[0]["abandoned"]
    for r in rec:
        r["h2s"] = (r["start"] - V[r["hv"]]["clkS"]) / F          # hand-off to start, frames, against the handler start of the V line
        r["build"] = r["tk"] / 3729.0
        ph["hand_to_start"].append(r["h2s"]); ph["build"].append(r["build"])
    b = [r["build"] for r in rec]
    out["build"] = dict(mean=statistics.mean(b), p50=pct(b, .5), p90=pct(b, .9), p99=pct(b, .99), over1=sum(x > 1 for x in b) / len(b), over2=sum(x > 2 for x in b) / len(b))
    out["h2s_mean"] = statistics.mean(ph["hand_to_start"]); out["h2s_p90"] = pct(ph["hand_to_start"], .9)
    # slots: walk the V lines; slot rule of cadence.h: 60 mode every vblank, 30 mode from the 2nd after the last hand-off
    handed = nostate = miss = 0; slots = 0
    last_hand_vb = -10
    for k in range(i0, i1):
        v, w = V[k], V[k + 1]                       # handler of v hands over (w shows the counter)
        mode = v.get("cad_mode", 0)
        vb = v["vb"]
        is_slot = (mode == 0) or (vb - last_hand_vb >= 2)
        did = w["handed"] > v["handed"]
        if did: last_hand_vb = vb
        if not is_slot: continue
        slots += 1
        if did: handed += 1
        elif w["gf"] == v["gf"]: nostate += 1       # no game interrupt between the two V lines: no new state
        else: miss += 1
    out["slots"] = dict(n=slots, handed=handed, miss=miss, nostate=nostate)
    # controller's own miss counters over the window
    out["cad_miss"] = dict(miss60=Vw[-1].get("miss60", 0) - Vw[0].get("miss60", 0), miss30=Vw[-1].get("miss30", 0) - Vw[0].get("miss30", 0), hands60=Vw[-1].get("hands60", 0) - Vw[0].get("hands60", 0), hands30=Vw[-1].get("hands30", 0) - Vw[0].get("hands30", 0), to30=Vw[-1].get("to30", 0) - Vw[0].get("to30", 0), to60=Vw[-1].get("to60", 0) - Vw[0].get("to60", 0))
    out["gtick"] = None
    return out


def show(o):
    if not o: print("no window"); return
    b = o["build"]; s = o["slots"]; c = o["cad_miss"]
    print("%s: W %.1f s, %d game ticks (%.1f a second), PIC %.1f a second (%d pictures), 30 mode %.0f%% of ticks, abandoned %d" % (o["run"], o["secs"], o["ticks"], o["ticks_s"], o["PIC"], o["pictures"], 100 * o["share30"], o["abandoned_in_window"]))
    gap = 30.0 - o["PIC"]; cap = 30.0 - o["ticks_s"] / 2.0; miss_pic = 0.5 * c["miss30"] / o["secs"]
    print("  PIC gap to 30: %.1f = ticks under 60 (30 - ticks/2) %.1f + slave misses (slot lost, half a picture each: %d misses) %.1f + rest %.1f" % (gap, cap, c["miss30"], miss_pic, gap - cap - miss_pic))
    print("  picture time (frames): mean %.2f p50 %.2f p90 %.2f p99 %.2f, over 1 frame %.0f%%, over 2 frames %.0f%%" % (b["mean"], b["p50"], b["p90"], b["p99"], 100 * b["over1"], 100 * b["over2"]))
    print("  hand-off to slave start (frames after the handler's V stamp): mean %.2f p90 %.2f" % (o["h2s_mean"], o["h2s_p90"]))
    print("  slots %d: handed %d (%.0f%%), slave busy MISS %d (%.0f%%), no new game state %d; controller: miss60 %d miss30 %d hands60 %d hands30 %d to30 %d to60 %d" % (s["n"], s["handed"], 100.0 * s["handed"] / max(1, s["n"]), s["miss"], 100.0 * s["miss"] / max(1, s["n"]), s["nostate"], c["miss60"], c["miss30"], c["hands60"], c["hands30"], c["to30"], c["to60"]))


if __name__ == "__main__":
    js = None
    args = sys.argv[1:]
    if "--json" in args:
        i = args.index("--json"); js = args[i + 1]; args = args[:i] + args[i + 2:]
    res = []
    for r in args:
        o = analyse(r); res.append(o); show(o)
    if js: json.dump(res, open(js, "w"), indent=1)
