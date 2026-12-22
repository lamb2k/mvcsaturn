#!/usr/bin/env python3
"""QSound key-on segments from qs.txt (frame address data): -> list of (frame, ch, bank, start, loop, end, rate, vol)"""
import sys, collections
def parse(path):
    st = collections.defaultdict(dict); ev = []
    for l in open(path):
        f, a, d = l.split(); f = int(f); a = int(a, 16); d = int(d, 16)
        if a >= 0x80: continue
        ch, reg = a >> 3, a & 7
        s = st[ch]; s[reg] = d
        if reg == 5 and 0 in s and 1 in s:
            ev.append((f, ch, (s[0] & 0x7fff), s[1], s.get(4, 0), s[5], s.get(2, 0)))
    return ev
if __name__ == "__main__":
    ev = parse(sys.argv[1]); print(len(ev))
    for e in ev[:15]: print(e)
