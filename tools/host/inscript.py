#!/usr/bin/env python3
"""Input script of a golden: from golden.bin.io.txt (the CPS2 I/O reads the MAME run made, V lines mark the arcade level 2 IRQs) write 'k w0 w1 w2' lines (hex) whenever
the input words 0x804000, 0x804010 and 0x804020 read in the segment after IRQ k differ from the segment before. build.py --inscript feeds them to the Saturn runtime from vblank k on.
usage: inscript.py golden.bin.io.txt > route.inscript"""
import sys

cur = {0x804000: 0xffff, 0x804010: 0xffff, 0x804020: 0xffff}
seg = {}
k = -1
rows = []
last = None


def flush():
    global last
    if k < 0 or not seg:
        return
    cur.update(seg)
    t = (cur[0x804000], cur[0x804010], cur[0x804020] | 1)
    if t != last:
        rows.append((k,) + t)
        last = t


for l in open(sys.argv[1]):
    if l[0] == "V":
        flush()
        k += 1
        seg = {}
        continue
    p = l.split()
    if len(p) >= 2 and k >= 0:
        a = int(p[0], 16)
        if a in cur:
            seg[a] = int(p[1], 16)
flush()
for r in rows:
    print("%d %x %x %x" % r)
