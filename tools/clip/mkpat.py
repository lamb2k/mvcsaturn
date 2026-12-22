#!/usr/bin/env python3
"""mkpat.py RUNDIR OUT.bin [N]: the tick pattern of a Ymir model run (V lines of mv.log), for the Yaba clip (lane steady30).
V lines come one per delivered game interrupt (vb), with the master clock clkM. From the first line of game mode 8 (the fight) the real vblank of each delivery is
r = round((clkM - clkM_fight_start) / 477273), kept strictly increasing. Output: bit r set = a game interrupt follows real vblank r after the fight start (1 bit a vblank, N bits, default 1,800).
Game derived timing: stays outside git."""
import re, sys
F = 477273.0
run, out = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 1800
V = []
for l in open(run + "/mv.log", errors="ignore"):
    m = re.match(r"V (\d+) gf=(\d+) mode=(\d+) clkM=(\d+)", l)
    if m: V.append(tuple(int(x) for x in m.groups()))
k0 = next(i for i, v in enumerate(V) if v[2] == 8)
c0 = V[k0][3]
bits = bytearray((N + 7) // 8); r_prev = -1; ticks = 0; stalls = []
rs = []
for v in V[k0:]:
    r = int(round((v[3] - c0) / F))
    if r <= r_prev: r = r_prev + 1
    if r >= N: break
    bits[r >> 3] |= 1 << (r & 7); r_prev = r; ticks += 1; rs.append(r)
open(out, "wb").write(bytes(bits))
gaps = [b - a for a, b in zip(rs, rs[1:])]
from collections import Counter
print("fight starts at V line", k0, "vb", V[k0][0], "gf", V[k0][1], "; ticks in the first %d vblanks: %d (%.1f a second); gaps in vblanks:" % (N, ticks, ticks * 60.0 / N), dict(sorted(Counter(gaps).items())))
