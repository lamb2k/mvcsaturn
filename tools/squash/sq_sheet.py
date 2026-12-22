#!/usr/bin/env python3
"""squash lane: comparison sheets.  Every panel is shown at the same 4:3 size (a TV shows 384 and 352 wide pictures across the same screen), same filter for all (Lanczos), labelled.
usage: sq_sheet.py CAPDIR FRAME OUTDIR [--zoom name:x0,y0,x1,y1 ...]   x, y in ARCADE (384 x 224) coordinates; the same region of the picture is cut from every method (x scaled by 352/384 for the 352 wide ones)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import sq_frame as Q, sq_methods as M

METHODS = [("ref", "ARCADE 384 (MAME frame, host rebuild)"), ("crop", "CROP 352 (today, HUD pulled in)"), ("offline", "(a) art shrunk offline"), ("nearest", "(b) nearest column drop"), ("hw", "(c) VDP1 scaled sprites + VDP2 zoom")]
PW, PH = 448, 336

def font(sz):
    try: return ImageFont.load_default(size=sz)
    except TypeError: return ImageFont.load_default()

def to43(a, w=PW, h=PH): return Image.fromarray(a).resize((w, h), Image.LANCZOS)

def panel(img, label):
    p = Image.new("RGB", (img.width, img.height + 16), (25, 25, 25)); p.paste(img, (0, 16)); ImageDraw.Draw(p).text((3, 1), label, fill=(255, 255, 0), font=font(12)); return p

def grid(panels, cols=3):
    rows = (len(panels) + cols - 1) // cols; w, h = panels[0].size
    S = Image.new("RGB", (cols * w + (cols - 1) * 4, rows * h + (rows - 1) * 4), (60, 60, 60))
    for i, p in enumerate(panels): S.paste(p, ((i % cols) * (w + 4), (i // cols) * (h + 4)))
    return S

def crop_region(a, box, W):
    x0, y0, x1, y1 = box; k = W / 384.0
    return a[y0:y1, int(round(x0 * k)):int(round(x1 * k))]

if __name__ == "__main__":
    d, fr, out = sys.argv[1], sys.argv[2], sys.argv[3]; os.makedirs(out, exist_ok=True)
    zooms = [z.split(":") for z in sys.argv[5:]] if len(sys.argv) > 4 and sys.argv[4] == "--zoom" else []
    F = Q.Frame(d, fr); sc = F.pick_bank(); print(fr, "rebuild match vs still", round(sc[0], 4))
    R = {m: M.render(F, m) for m, _ in METHODS}
    mame = np.array(F.still)
    panels = [panel(to43(R[m]), lab) for m, lab in METHODS]
    panels.append(panel(to43(mame), "MAME still (arcade 384, for reference)"))
    grid(panels).save(f"{out}/sheet_{fr}.png")
    for name, box in zooms:
        box = tuple(int(v) for v in box.split(","))
        ps = []
        for m, lab in METHODS:
            reg = crop_region(R[m], box, R[m].shape[1]); h = reg.shape[0]; w = reg.shape[1]
            # same displayed size for all: arcade region box width x height at 4:3 shape scaled by Z
            Z = 6; dw = int((box[2] - box[0]) * Z * (448 / 384.0)); dh = int((box[3] - box[1]) * Z * 1.5)
            ps.append(panel(Image.fromarray(reg).resize((dw, dh), Image.NEAREST), lab))
        grid(ps, cols=min(3, len(ps))).save(f"{out}/zoom_{fr}_{name}.png")
