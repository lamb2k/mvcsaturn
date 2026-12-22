#!/usr/bin/env python3
"""Still pair: Saturn (Yaba screenshot) next to MAME (384 x 224 snapshot) and their absolute difference, plus the share of pixels within a summed RGB difference of 48.
The Yaba screenshot (800 x 612, picture in rows 52..560) is cropped to the picture and box scaled to 352 x 224, the MAME still is cropped to x 16..367 (the Saturn picture crops 16 px each side, docs/notes/GFX.md section 1).
usage: pair.py SATURN.png MAME.png OUT.png [--label text]      prints "within48 <percent>"
Tier: EMULATOR vs MAME."""
import sys
from PIL import Image, ImageChops, ImageDraw
import numpy as np

sat = Image.open(sys.argv[1]).convert("RGB")
mame = Image.open(sys.argv[2]).convert("RGB")
label = sys.argv[5] if len(sys.argv) > 5 and sys.argv[4] == "--label" else ""
s = sat.crop((0, 52, 800, 561)).resize((352, 224), Image.BOX)   # the Yaba screenshot is 800 x 612: the picture is rows 52..560, black bars above and below (measured 2026-11-16; the first pairs scaled the bars too)
m = mame.crop((16, 0, 368, 224))
d = ImageChops.difference(s, m)
a = np.asarray(d).astype(int).sum(axis=2)
pct = 100.0 * (a <= 48).mean()
W = 352 * 3 + 20
out = Image.new("RGB", (W, 224 + 16), (20, 20, 20))
for i, im in enumerate((s, m, d)):
    out.paste(im, (i * 362, 16))
dr = ImageDraw.Draw(out)
dr.text((2, 2), f"Saturn (Yaba)    MAME    abs diff   {label}  within48 {pct:.1f}%", fill=(255, 255, 255))
out.save(sys.argv[3])
print(f"within48 {pct:.1f}")
