#!/usr/bin/env python3
"""mvabt.py RUN [--nm NM.txt]: game ticks a frame of the A/B blocks of one `mvy.py --ab` run (lane mastercpu, RUNTIME 70; MODELLED-YMIR).
Needs an image built with -DSAT_GT_RING and the run's --dumpsym sat_gt_ring:4096 (ticks gained per vblank entry, index = vblank count mod 4096). For each block: value of the switch, vblanks, stalls (intervals of more than
2.5 frames, left out), game ticks a frame without the stalls, master cycles of the tick (V lines t) and handler (h) a vblank, task runs (polls) a vblank, and the share of 6 vblank cycles with a lost tick.
The last table: mean of the blocks with value 0 and with value 1, and the ratio. Blocks of one run play the same part of the fight (ABBA order cancels a drift)."""
import os, re, sys, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan
F = 477273.0


def main():
    run = sys.argv[1].rstrip("/\\")
    ring = None; blocks = {}; dumps = {}
    for l in open(run + "/run.log", errors="ignore"):
        m = re.search(r"sym sat_gt_ring ([0-9a-f ]+)", l)
        if m: ring = bytes.fromhex(m.group(1).replace(" ", ""))
        m = re.search(r"ab block (\d+) value (\d+) from vblank (\d+)", l)
        if m: blocks[int(m.group(1))] = [int(m.group(2)), int(m.group(3)), None]
        m = re.search(r"ab block (\d+) dump at vblank (\d+)", l)
        if m: dumps[int(m.group(1))] = int(m.group(2))
    V, _ = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
    by = {v["vb"]: v for v in V}
    res = {0: [], 1: []}
    print("block value vblanks stalls ticks/frame(no stall) tick_kcyc handler_kcyc polls/vbl lostticks%")
    for k in sorted(blocks):
        val, a, _ = blocks[k]
        b = dumps.get(k)
        if b is None: continue
        rows = []
        for vb in range(a + 2, b):
            if vb in by and vb - 1 in by:
                iv = (by[vb]["clkM"] - by[vb - 1]["clkM"]) / F
                dt = by[vb]["t"] - by[vb - 1]["t"]; dh = by[vb]["h"] - by[vb - 1]["h"]
                if dt < 0 or dh < 0: continue      # the profile window reset of the block start zeroes the counters once
                rows.append((vb, ring[vb & 4095] if ring else 0, iv, by[vb]["runs"] - by[vb - 1]["runs"], dt, dh))
        ns = [r for r in rows if r[2] <= 2.5]
        if len(ns) < 20: continue
        tf = sum(r[1] for r in ns) / len(ns)
        out = (val, len(rows), len(rows) - len(ns), tf, statistics.mean(r[4] for r in ns) / 1000, statistics.mean(r[5] for r in ns) / 1000, statistics.mean(r[3] for r in ns), 100.0 * sum(1 for r in ns if r[1] == 0) / len(ns))
        print("%2d %d %4d %3d %.3f %6.1f %5.1f %5.1f %5.1f" % ((k,) + out))
        res[val].append(out)
    for v in (0, 1):
        if res[v]: print("value %d: blocks %d ticks/frame %.3f tick kcyc %.1f handler kcyc %.1f polls %.1f lost%% %.1f" % (v, len(res[v]), statistics.mean(r[3] for r in res[v]), statistics.mean(r[4] for r in res[v]), statistics.mean(r[5] for r in res[v]), statistics.mean(r[6] for r in res[v]), statistics.mean(r[7] for r in res[v])))
    if res[0] and res[1]: print("ratio ticks/frame on/off %.3f" % (statistics.mean(r[3] for r in res[1]) / statistics.mean(r[3] for r in res[0])))


if __name__ == "__main__":
    main()
