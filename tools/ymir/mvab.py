#!/usr/bin/env python3
"""mvab.py RUN NM.txt [--json F]: read the A/B blocks of one run of `mvy.py --ab` (lane master, RUNTIME 61). Every figure is MODELLED-YMIR.

Block k of RUN holds the master's profile (hwprof_bKK.txt, window = the vblanks named in its WINDOW line) with the switch(es) at the value run.log gives ("ab block K value V"). Adjacent blocks play the same part of
the fight, so the cost of the code is compared on the same work: master cycles (CPU 0 game tick plus CPU 2 vblank handler; instructions * 1.06 + the model's stall cycles) per 1,000 instructions of lifted game code
(`_f_<hex>` symbols, which the switches do not change), without the ROM piece wait; the cost of the lookup code alone (opx_*, f_dispatch) per 1,000 game instructions; and the tick length
(clkM between two vblank probe lines, in frames of 477,273 cycles): mean, median, p90, p99, and the excess over one frame split into short overruns (an interval up to 2.5 frames: work) and stalls (longer: ROM piece waits).
The last table gives value, blocks, and the mean over its blocks, then the ratio of value 1 to value 0."""
import json, os, re, sys, bisect, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan  # noqa: E402
F = 477273.0
KINDS = [("sched", r"_f_318$|_f_48c$|_f_trap4$|_to_sched$|_sat_switch$"), ("opx", r"_opx_|_mvc_opx"), ("romwait", r"_mvc_romz|_rom_(fetch|finish|issue|drain|pick)"), ("rfp", r"_mvc_rfp|_mvc_ld32"), ("disp", r"_f_dispatch$"), ("ovl", r"_mvc_ovl|_ovl_|_sat_ovl"),
         ("handoff", r"_mvc_isl|_sat_gfx|_sat_flip|_hand|_pal"), ("glue", r"_IOW|_IOR|_sat_vblank|_sat_switch|_to_sched|_f_trap|_f_dispatch_site|_f_sysreg|_f_setsr|_mvc_pace|^___"), ("game", r"_f_[0-9a-f]+$")]


def syms(nm):
    L = []
    for l in open(nm):
        p = l.split()
        if len(p) == 3 and p[1] in "tT":
            try: L.append((int(p[0], 16), p[2]))
            except ValueError: pass
    L.sort(); return L


def block(path, L, A):
    ins = {}; cyc = {}; win = None
    for l in open(path, errors="ignore"):
        if l.startswith("WINDOW"):
            m = re.match(r"WINDOW vb (\d+) \.\. (\d+)", l); win = (int(m.group(1)), int(m.group(2)))
        elif l.startswith("P ") and l.split()[1] in "02":
            _, c, a, e, pen = l.split(); a = int(a, 16); e = int(e); pen = int(pen)
            i = bisect.bisect(A, a) - 1; n = L[i][1] if i >= 0 else "?"; k = "other"
            for name, rx in KINDS:
                if re.search(rx, n): k = name; break
            ins[k] = ins.get(k, 0) + e; cyc[k] = cyc.get(k, 0) + e * 1.06 + pen
    return win, ins, cyc


def pct(a, q):
    a = sorted(a); return a[min(len(a) - 1, int(q * len(a)))] if a else 0


def main():
    run = sys.argv[1].rstrip("/\\"); nm = sys.argv[2]; L = syms(nm); A = [a for a, _ in L]
    V, _ = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    vals = {}
    for l in open(run + "/run.log"):
        m = re.search(r"ab block (\d+) value (\d+) from vblank (\d+)", l)
        if m: vals[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    rows = []
    for k in sorted(vals):
        fn = run + "/hwprof_b%02d.txt" % k
        if not os.path.exists(fn): continue
        win, ins, cyc = block(fn, L, A)
        if not win: continue
        W = [v for v in V if win[0] <= v["vb"] <= win[1]]
        iv = [(W[i + 1]["clkM"] - W[i]["clkM"]) / F for i in range(len(W) - 1) if W[i + 1]["clkM"] > W[i]["clkM"]]
        if len(iv) < 20: continue
        g = ins.get("game", 1) / 1000.0; tot = sum(cyc.values()); nw = tot - cyc.get("romwait", 0)
        r = dict(block=k, value=vals[k][0], vb=win, ticks=len(iv), mean=statistics.mean(iv), p50=pct(iv, .5), p90=pct(iv, .9), p99=pct(iv, .99),
                 tps=60.0 / statistics.mean(iv), work_over=sum(x - 1 for x in iv if 1 < x <= 2.5) / len(iv), stall=sum(x - 1 for x in iv if x > 2.5) / len(iv), n_stall=sum(1 for x in iv if x > 2.5),
                 game_ins_k=g, gins_per_vb=1000.0 * g / len(iv), nowait_per_kins=nw / g, opx_per_kins=cyc.get("opx", 0) / g, disp_per_kins=cyc.get("disp", 0) / g, rfp_per_kins=cyc.get("rfp", 0) / g, romwait_per_kins=cyc.get("romwait", 0) / g,
                 game_per_kins=cyc.get("game", 0) / g, ovl_per_kins=cyc.get("ovl", 0) / g, nowait_per_tick=nw / len(iv), sched_per_vb=cyc.get("sched", 0) / len(iv), work_per_vb=(nw - cyc.get("sched", 0) - cyc.get("ovl", 0)) / len(iv), lookup_per_tick=(cyc.get("opx", 0) + cyc.get("disp", 0)) / len(iv))
        rows.append(r)
    print("%-5s %-3s %-12s %5s | %5s %5s %5s %5s %6s | %6s %6s %3s | %7s | cycles per 1k game ins: %6s %5s %5s %5s %5s | per tick %7s %7s" % ("block", "val", "vblanks", "ticks", "mean", "p50", "p90", "p99", "ticks/s", "wkOver", "stall", "n", "gameKin", "nowait", "opx", "disp", "rfp", "rwait", "nowait", "lookup"))
    for r in rows:
        print("%-5d %-3d %5d-%-6d %5d | %5.2f %5.2f %5.2f %5.2f %6.1f | %6.3f %6.3f %3d | %7.0f | %6.0f %5.0f %5.0f %5.0f %5.0f | %7.0f %7.0f" % (r["block"], r["value"], r["vb"][0], r["vb"][1], r["ticks"], r["mean"], r["p50"], r["p90"], r["p99"], r["tps"], r["work_over"], r["stall"], r["n_stall"],
                                                                         r["game_ins_k"], r["nowait_per_kins"], r["opx_per_kins"], r["disp_per_kins"], r["rfp_per_kins"], r["romwait_per_kins"], r["nowait_per_tick"], r["lookup_per_tick"]))
    out = {}
    for v in sorted({r["value"] for r in rows}):
        R = [r for r in rows if r["value"] == v]
        out[v] = {k: statistics.mean(r[k] for r in R) for k in ("mean", "p50", "tps", "work_over", "stall", "nowait_per_kins", "opx_per_kins", "disp_per_kins", "rfp_per_kins", "romwait_per_kins", "game_per_kins", "ovl_per_kins", "nowait_per_tick", "lookup_per_tick", "game_ins_k", "gins_per_vb", "sched_per_vb", "work_per_vb")}
        out[v]["blocks"] = len(R)
    print()
    for v, d in out.items():
        print("value %d (%d blocks): " % (v, d["blocks"]) + ", ".join("%s %.3f" % (k, x) for k, x in d.items() if k != "blocks"))
    if 0 in out and 1 in out:
        a, b = out[0], out[1]
        print("1 against 0: nowait per 1k game ins %+.1f%%, opx %+.1f%%, disp %+.1f%%, rfp %+.1f%%, game %+.1f%%, ovl %+.1f%%, ticks/s %+.2f (%.2f to %.2f), lifted game instructions per vblank %+.1f%% (%.0f to %.0f); work cycles per vblank (no ROM piece wait, no overlay call and load, no scheduler spin f_318 f_48c f_trap4 to_sched sat_switch) %+.1f%% (%.0f to %.0f), scheduler spin per vblank %.0f to %.0f" % (
            100 * (b["nowait_per_kins"] / a["nowait_per_kins"] - 1), 100 * (b["opx_per_kins"] / a["opx_per_kins"] - 1), 100 * (b["disp_per_kins"] / a["disp_per_kins"] - 1), 100 * (b["rfp_per_kins"] / a["rfp_per_kins"] - 1),
            100 * (b["game_per_kins"] / a["game_per_kins"] - 1), 100 * (b["ovl_per_kins"] / max(1, a["ovl_per_kins"]) - 1), b["tps"] - a["tps"], a["tps"], b["tps"], 100 * (b["gins_per_vb"] / a["gins_per_vb"] - 1), a["gins_per_vb"], b["gins_per_vb"], 100 * (b["work_per_vb"] / a["work_per_vb"] - 1), a["work_per_vb"], b["work_per_vb"], a["sched_per_vb"], b["sched_per_vb"]))
    if "--json" in sys.argv: json.dump(dict(rows=rows, by_value=out), open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)


if __name__ == "__main__":
    main()
