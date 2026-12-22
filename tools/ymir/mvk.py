#!/usr/bin/env python3
"""mvk.py RUN NM.txt...: master cycles per 1,000 lifted game instructions by kind, for runs of different fights (lane mastercpu, RUNTIME 70; MODELLED-YMIR).
A run's window is another part of another fight at every layout, so cycles a tick do not compare between images; the lookup and check code does the same job for the same game instructions, so cycles per 1,000 game instructions do.
usage: mvk.py RUN1 NM1 [RUN2 NM2 ...]  (prints one line per run)"""
import bisect, re, sys
KINDS = [("sched", r"^_f_318$|^_f_48c$|^_f_trap4$|^_to_sched$|^_sat_switch$"), ("opx", r"_opx_|_mvc_opx"), ("rfp", r"_mvc_rfp|_mvc_ld32|___ashrsi3|___lshrsi3|___ashlsi3"), ("disp", r"_f_dispatch"),
         ("romwait", r"_mvc_romz|_rom_(fetch|finish|issue|drain|pick)"), ("ovlcall", r"_mvc_ovl|_ovl_|_sat_ovl"), ("handoff", r"_mvc_isl|_sat_gfx|_sat_flip|_hand|_pal|_sat_v2g|_sat_v1"), ("game", r"_f_[0-9a-f]+$")]
print("%-10s %8s %6s %6s %6s %6s %6s %7s" % ("run", "game_ins", "opx", "rfp", "disp", "ovlcall", "handoff", "sched"))
args = sys.argv[1:]
for run, nm in zip(args[::2], args[1::2]):
    L = []
    for l in open(nm):
        p = l.split()
        if len(p) == 3 and p[1] in "tT":
            try: L.append((int(p[0], 16), p[2]))
            except ValueError: pass
    L.sort(); A = [a for a, _ in L]
    ins = {}; cyc = {}
    for l in open(run + "/hwprof_run.txt", errors="ignore"):
        if l.startswith("P 0 ") or l.startswith("P 2 "):
            p = l.split()
            if len(p) != 5: continue
            a = int(p[2], 16); e = int(p[3]); pen = int(p[4]); i = bisect.bisect(A, a) - 1; n = L[i][1] if i >= 0 else "?"; k = "other"
            for name, rx in KINDS:
                if re.search(rx, n): k = name; break
            ins[k] = ins.get(k, 0) + e; cyc[k] = cyc.get(k, 0) + e * 1.06 + pen
    g = ins.get("game", 1) / 1000.0
    print("%-10s %8d %6.0f %6.0f %6.0f %6.0f %6.0f %7.0f" % (run.rstrip("/").split("/")[-1], ins.get("game", 0), cyc.get("opx", 0) / g, cyc.get("rfp", 0) / g, cyc.get("disp", 0) / g, cyc.get("ovlcall", 0) / g, cyc.get("handoff", 0) / g, cyc.get("sched", 0) / g))
