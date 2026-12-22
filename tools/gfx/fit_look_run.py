#!/usr/bin/env python3
"""fit lane: make the look stills. usage: fit_look_run.py CAPDIR OUTDIR   (CAPDIR holds the L1 / L2 capture folders of fit_cap.lua; env AW_TILES AW_SETS STG_GFX)
Per capture and scale: <fighter>_<pose>_<scale>.png at 2x (nearest neighbour), then contact.png (fighter rows, scale columns, 1x), crops.png (fighter area at 3x)."""
import os, sys, json, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stages"))
import numpy as np
from PIL import Image, ImageDraw
import fit_look as L, cps2layers as C

capdir, outdir = sys.argv[1], sys.argv[2]; os.makedirs(outdir, exist_ok=True)
tiles = np.load(os.environ["AW_TILES"], mmap_mode="r"); regs = json.load(open(os.environ["AW_SETS"]))["regions"]
JOBS = [("Venom", "idle", "L1", "03880"), ("Venom", "high-kick", "L1", "05883"), ("Captain-America", "idle", "L1", "21462"), ("Captain-America", "kick", "L1", "23457"),
        ("Hulk", "idle", "L2", "20444"), ("Hulk", "punch", "L2", "21257")]
SCALES = [("original", None), ("w92", (0.9167, 1.0)), ("w75", (0.75, 1.0)), ("w75h75", (0.75, 0.75))]
gfx = C.Gfx(); rows = []; crops = []
for name, pose, d, fr in JOBS:
    p = "%s/%s/" % (capdir, d); lo, hi = regs[name]
    bank = int([l for l in open(p + "regs_%s.txt" % fr) if l.startswith("bank")][0].split()[1])
    ob = open(p + "obj%d_%s.bin" % (1 if bank == 0 else 2, fr), "rb").read()
    pal = np.frombuffer(open(p + "pal_%s.bin" % fr, "rb").read(), np.uint8).reshape(-1, 3)
    still = np.array(Image.open(p + "full_%s.png" % fr).convert("RGB"))
    for a, b in (("vram_%s.bin", "c%s_vram.bin"), ("regs_%s.txt", "c%s_regs.txt"), ("pal_%s.bin", "c%s_pal.bin")):
        if not os.path.exists(p + b % fr): shutil.copy(p + a % fr, p + b % fr)
    bg = C.render_reference(C.Capture.load(p + "c" + fr), gfx)
    objs = L.objects(ob); ox, oy = -64, -16          # CPS2 visible area origin (64, 16); calibrate() found the same offset on every capture whose match was good
    fo = [o for o in objs if lo <= o["code"] <= hi]; no = [o for o in objs if not (lo <= o["code"] <= hi)]
    cvf, mkf = L.render(fo, tiles, pal, ox, oy); sc = (np.abs(cvf.astype(int) - still.astype(int)).sum(2)[mkf] < 24).mean()
    print(name, pose, "bank", bank, "objects", len(objs), "fighter objects", len(fo), "offset", ox, oy, "match %.3f" % sc, flush=True)
    f1, m1 = L.render(fo, tiles, pal, ox, oy)                 # fighter at full scale: its coverage is what gets replaced
    other, mo = L.render(no, tiles, pal, ox, oy)
    base = bg.copy(); base[mo] = other[mo]                    # background with the non-fighter sprites, fighter removed
    ys, xs = np.nonzero(m1); box = (xs.min(), ys.min(), xs.max(), ys.max())
    row = []
    for lab, sh in SCALES:
        if sh is None: out = still.copy()
        else:
            f2, m2 = L.render(fo, tiles, pal, ox, oy, shrink=sh)
            out = still.copy(); out[m1] = base[m1]; out[m2] = f2[m2]
        Image.fromarray(out).resize((768, 448), Image.NEAREST).save("%s/%s_%s_%s.png" % (outdir, name, pose, lab))
        row.append(out)
    rows.append(row)
    x0, y0, x1, y1 = max(0, box[0] - 8), max(0, box[1] - 8), min(384, box[2] + 8), min(224, box[3] + 8)
    crops.append([Image.fromarray(o[y0:y1, x0:x1]).resize(((x1 - x0) * 3, (y1 - y0) * 3), Image.NEAREST) for o in row])
W, H = 384, 224
sheet = Image.new("RGB", (len(SCALES) * W, len(rows) * H))
for r, row in enumerate(rows):
    for c, o in enumerate(row): sheet.paste(Image.fromarray(o), (c * W, r * H))
sheet.save(outdir + "/contact.png"); print("contact", sheet.size)
for i, (name, pose, d, fr) in enumerate(JOBS):
    cw = sum(c.size[0] for c in crops[i]) + 6 * len(SCALES); ch = max(c.size[1] for c in crops[i])
    cs = Image.new("RGB", (cw, ch), (255, 0, 255)); x = 0
    for c in crops[i]: cs.paste(c, (x, 0)); x += c.size[0] + 6
    cs.save("%s/crops_%s_%s.png" % (outdir, name, pose))
