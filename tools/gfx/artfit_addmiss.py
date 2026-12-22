#!/usr/bin/env python3
"""artfit lane (2026-11-17): add the settled tile misses a Yaba run recorded (stills.py writes missing_tiles.txt, one "MODE CODE" line each, mode in hex) to a common code list.
The census of artfit_common.py only sees what the MAME routes drew; a screen the routes did not reach (the win quote of other winners, the continue hint text, the game over letters) shows up here.
usage: artfit_addmiss.py CODES.txt MISSING_TILES.txt MODES [OUT.txt]      MODES: comma list of hex game modes, e.g. 8,c,10,14 (default writes CODES.txt in place)"""
import sys
codes, miss, modes = sys.argv[1], sys.argv[2], {m.lower() for m in sys.argv[3].split(",")}
out = sys.argv[4] if len(sys.argv) > 4 else codes
have = {int(l.split()[0], 16) for l in open(codes) if l.strip()}
add = set()
for l in open(miss):
    p = l.split()
    if len(p) == 2 and p[0].lower() in modes: add.add(int(p[1], 16))
open(out, "w", newline="\n").write("".join("%x\n" % c for c in sorted(have | add)))
print("%d codes, %d added" % (len(have | add), len(add - have)))
