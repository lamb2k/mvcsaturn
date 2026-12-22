#!/usr/bin/env python3
"""Generate a probe.lua edge file: boot, coin, 1P start, pick two characters (grid row,col), partner (row,col), menus, then mash.
usage: gen_seq.py r1,c1 r2,c2 pr,pc mash_frames seed [stage-poke...] > seq   (prints fight_start frame on stderr)"""
import sys
def tap(ev, f, name, on=4):
    ev.append((f, name, 1)); ev.append((f + on, name, 0))
def pick(ev, f, r, c):
    for _ in range(3): tap(ev, f, "P1 Left"); f += 8
    for _ in range(5): tap(ev, f, "P1 Up"); f += 8
    for _ in range(c): tap(ev, f, "P1 Right"); f += 8
    for _ in range(r): tap(ev, f, "P1 Down"); f += 8
    f += 20; tap(ev, f, "P1 Button 1", 6); return f + 60
def partner(ev, f, r, c):
    for _ in range(4): tap(ev, f, "P1 Left"); f += 8
    for _ in range(5): tap(ev, f, "P1 Up"); f += 8
    for _ in range(c): tap(ev, f, "P1 Right"); f += 8
    for _ in range(r): tap(ev, f, "P1 Down"); f += 8
    f += 20; tap(ev, f, "P1 Button 1", 6); return f + 60
def build(a, b, p, mash, seed, extra=()):
    ev = []
    tap(ev, 1200, "Coin 1", 8); tap(ev, 1220, "Coin 1", 8); tap(ev, 1500, "1 Player Start", 6)
    f = 1700
    f = pick(ev, f, *a); f = pick(ev, f, *b); f = partner(ev, f, *p)
    tap(ev, f, "P1 Button 1", 6); f += 90          # mode select
    tap(ev, f, "P1 Button 1", 6); f += 400         # speed select, load, intro
    lines = ["%d %s %d" % e for e in sorted(ev)]
    lines.append("%d mash %d %d %d" % (f, f, f + mash, seed))
    lines += ["%d %s" % (f + n, s) for n, s in sorted(extra)]
    return lines, f
if __name__ == "__main__":
    a = tuple(map(int, sys.argv[1].split(","))); b = tuple(map(int, sys.argv[2].split(","))); p = tuple(map(int, sys.argv[3].split(",")))
    extra = [(int(x.split(":")[0]), x.split(":", 1)[1]) for x in sys.argv[6:]]
    lines, f = build(a, b, p, int(sys.argv[4]), int(sys.argv[5]), extra)
    print("\n".join(lines)); print(f, file=sys.stderr)
