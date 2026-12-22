#!/usr/bin/env python3
"""Decode 68000 sound messages from a probe.lua sc.txt (FIT_SC=1: "frame addr data" writes to 0x618000-0x619fff).
A message block ends at the write to word offset 0x1e. Returns [(frame, {word_offset: byte})]; class = m[0], id = m[2], pan = m[0xe].
Host tool. Tier: MAME (68000 write tap)."""
import sys

def msgs(path):
    cur = {}; out = []
    for l in open(path):
        f, o, d = l.split()
        o = int(o, 16) - 0x618000
        if not 0 <= o < 0x20: continue
        cur[o & ~1] = int(d, 16) & 0xff
        if o in (0x1e, 0x1f):
            out.append((int(f), cur)); cur = {}
    return out

if __name__ == "__main__":
    a, b = int(sys.argv[2]), int(sys.argv[3])
    for f, m in msgs(sys.argv[1]):
        if a <= f <= b: print(f, "cls %02x id %02x pan %02x" % (m.get(0, 0), m.get(2, 0), m.get(0xe, 0)), {hex(k): hex(v) for k, v in m.items() if k in (0xc, 0x10, 0x14) and v})
