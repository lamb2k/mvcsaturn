#!/usr/bin/env python3
"""Sprite tile census from cap.lua dumps (obj1_/obj2_ banks of every dumped frame): one line per tile code (hex code, first frame, last frame, frames seen), the format art_build.py reads.
usage: census_dumps.py DIR OUT.txt [FIRST LAST]"""
import glob, os, re, struct, sys
d, out = sys.argv[1], sys.argv[2]
lo, hi = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 10 ** 9)
cen = {}
for f in sorted(glob.glob(os.path.join(d, "obj[12]_*.bin"))):
    fr = int(re.search(r"_(\d+)\.bin", f).group(1))
    if not lo <= fr <= hi:
        continue
    raw = open(f, "rb").read()
    for i in range(0x400):
        xw, yw, cw, aw = struct.unpack_from(">4H", raw, i * 8)
        if yw >= 0x8000 or aw >= 0xff00:
            break
        code = cw + ((yw & 0x6000) << 3)
        nx, ny, fx, fy = ((aw >> 8) & 15) + 1, ((aw >> 12) & 15) + 1, (aw >> 5) & 1, (aw >> 6) & 1
        for ty in range(ny):
            for tx in range(nx):
                t = code + (nx - 1 - tx if fx else tx) + 0x10 * (ny - 1 - ty if fy else ty) if (fx or fy) else (code & ~0xf) + ((code + tx) & 0xf) + 0x10 * ty
                c = cen.setdefault(t & 0x3ffff, [fr, fr, 0, -1])
                c[1] = fr
                if c[3] != fr:
                    c[2] += 1; c[3] = fr
with open(out, "w") as o:
    for k in sorted(cen):
        c = cen[k]
        o.write(f"{k:x} {c[0]} {c[1]} {c[2]}\n")
print(len(cen), "tile codes")
