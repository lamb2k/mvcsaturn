#!/usr/bin/env python3
"""Check the Z80 bank-write taps (bankwr.lua, bw.txt) against the static sample directory (z80samples.py): at each bank-register write (Z80 PC 0x1444)
the value written must equal byte 0 of the directory entry of the channel's sample id (channel struct IX+46/47), with no other state involved.
usage: bankcheck.py z80prog.bin bw.txt [bw.txt...]. Host tool. Tier: MAME taps."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import z80samples
img = open(sys.argv[1], "rb").read(); d = z80samples.directory(img)
tot = ok = nodir = 0; pcs = set(); bad = []
for p in sys.argv[2:]:
    for l in open(p):
        a = l.split()
        if len(a) < 10 or a[3] != "0": continue
        b = bytes.fromhex(a[9]); sid = b[47] << 8 | b[46]
        tot += 1; pcs.add(a[1]); bank = int(a[4], 16) & 0x7f
        if sid not in d: nodir += 1; continue
        if d[sid][0] == bank: ok += 1
        else: bad.append((p, a[0], hex(sid), bank, d[sid][0]))
print("bank writes", tot, "writer PCs", sorted(pcs), "equal to directory byte 0 of the channel's sample id", ok, "sid not in directory", nodir, "mismatch", len(bad), bad[:5])
