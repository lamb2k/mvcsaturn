#!/usr/bin/env python3
"""mixed lane (2026-11-16): look stills for the mixed sharpness rule. From a MAME capture (fit_cap.lua) it draws the fighter's sprite objects with the block table of a plan (mixed_plan.plan): a block that is in the table is
drawn the way the Saturn sprite path would draw it (MIXED.md section 6): its stored texture (the block resampled at its scale, cut into 16x16 tiles from the top left corner) as one scaled quad per stored tile, each quad
16 / scale pixels wide with cumulative rounding of the edges, nearest neighbour texels, horizontal and vertical flips applied to the quad (positions mirrored from the block's far edge); a block not in the table is drawn as the CPS tile.
Output stays outside git (derived game art, owner's eyes only). usage: mixed_look.py OUTDIR   env: AW_* as mixed_plan.py, STG_GFX, FIT_CAP (fit lane capture folder with L1, L2), MIX_CAP (this lane captures VCA, JH)"""
import os, sys, json, shutil
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stages"))
import mixed_plan as P, fit_look as L, fit_scale as FS, fit_frame as F, cps2layers as C

def tile_edges(n_tiles, scale, limit):
    """dest edges of the stored tiles along one axis: tile i covers [round(16 i / s), round(16 (i + 1) / s)) clipped to limit"""
    return [(int(round(16.0 * i / scale)), min(limit, int(round(16.0 * (i + 1) / scale)))) for i in range(n_tiles)]

def axis_map(n_px, scale, flip):
    """for each dest pixel along one axis of a block n_px (= 16 n) wide: the texel coordinate in the stored (unflipped) texture, -1 where no quad covers it"""
    mt = (int(round(n_px * scale)) + 15) // 16
    src = np.full(n_px, -1, np.int32)
    for i in range(mt):
        d0, d1 = int(round(16.0 * i / scale)), int(round(16.0 * (i + 1) / scale)); w = d1 - d0
        for p in range(d0, d1):
            t = ((p - d0) * 16) // w
            dst = n_px - 1 - p if flip else p
            if 0 <= dst < n_px: src[dst] = 16 * i + t
    return src

def draw_block(o, tiles, scale):
    """pens of the block as drawn from its stored texture (scale = (sx, sy))"""
    pens = np.zeros((16 * o["ny"], 16 * o["nx"]), np.uint8)
    for (tx, ty), t in L.tile_ids({**o, "fx": 0, "fy": 0}).items():
        px = F.tile_pixels(bytes(np.asarray(tiles[t]))) if t < len(tiles) else np.zeros((16, 16), np.uint8)
        pens[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16] = px
    rs = FS.resample(pens, scale[0], scale[1])
    H = (rs.shape[0] + 15) // 16 * 16; W = (rs.shape[1] + 15) // 16 * 16
    tex = np.zeros((H, W), np.uint8); tex[:rs.shape[0], :rs.shape[1]] = rs
    sx = axis_map(16 * o["nx"], scale[0], o["fx"]); sy = axis_map(16 * o["ny"], scale[1], o["fy"])
    out = np.zeros_like(pens)
    ok_x = sx >= 0; ok_y = sy >= 0
    sub = tex[np.ix_(np.where(ok_y, sy, 0), np.where(ok_x, sx, 0))]
    sub[~ok_y, :] = 0; sub[:, ~ok_x] = 0
    return sub

def render(objs, tiles, pal, ox, oy, table, ci, bank):
    """table: plan dict (shrunk, bscale, scales) or None (full)"""
    cv = np.zeros((224, 384, 3), np.uint8); mk = np.zeros((224, 384), bool); nshr = 0
    for o in objs:
        key = ((o["code"] & 0xffff) | bank, o["nx"], o["ny"])
        if table and key in table["shrunk"]:
            pens = draw_block(o, tiles, table["scales"][table["bscale"][key]]); nshr += 1
        else:
            pens = L.block_pens(o, tiles)
        rgb, m = L.colorize(pens, pal, o["pal"]); x, y = L.place(o, ox, oy); L.draw(cv, mk, rgb, m, x, y)
    return cv, mk, nshr

JOBS = [  # fighter, label, capture dir, frame, character index (specials chosen where the object render matched the still best; hypers were dropped: render mismatch, see MIXED.md)
    ("Venom", "everyday: high kick", "$FIT_CAP/L1", "05883", 6), ("Venom", "special", "$MIX_CAP/VCA", "10935", 6),
    ("Hulk", "everyday: punch", "$FIT_CAP/L2", "21257", 3), ("Hulk", "special", "$MIX_CAP/JH", "55287", 3),
    ("Captain-America", "everyday: kick", "$FIT_CAP/L1", "23457", 2), ("Captain-America", "special", "$MIX_CAP/VCA", "60540", 2),
]
VARIANTS = [("original (full)", None), ("mixed: specials+hypers 75% (owner rule T3)", ("T3_mixed", None, None)), ("all fighter art 75% (fallback)", ("T5_all75", None, None)),
            ("everyday 75%, rare 50% (fits 922)", ("T4_mixed_plus", (0.5, 0.5), (0.75, 0.75)))]

if __name__ == "__main__":
    outdir = sys.argv[1]; os.makedirs(outdir, exist_ok=True)
    tiles = np.load(os.environ["AW_TILES"], mmap_mode="r"); regs = json.load(open(os.environ["AW_SETS"]))["regions"]
    gfx = C.Gfx(); rom = P.env()["rom"]; plans = {}; rows = []; crops = []; report = []
    for name, lab, d, fr, ci in JOBS:
        d = os.path.expandvars(d); p = d + "/"; lo, hi = regs[name]; bank = (rom.w(0xe5580 + 2 * ci) // 2) << 16
        bk = int([l for l in open(p + "regs_%s.txt" % fr) if l.startswith("bank")][0].split()[1])
        ob = open(p + "obj%d_%s.bin" % (1 if bk == 0 else 2, fr), "rb").read()
        pal = np.frombuffer(open(p + "pal_%s.bin" % fr, "rb").read(), np.uint8).reshape(-1, 3)
        still = np.array(Image.open(p + "full_%s.png" % fr).convert("RGB"))
        for a, b in (("vram_%s.bin", "c%s_vram.bin"), ("regs_%s.txt", "c%s_regs.txt"), ("pal_%s.bin", "c%s_pal.bin")):
            if not os.path.exists(p + b % fr): shutil.copy(p + a % fr, p + b % fr)
        bg = C.render_reference(C.Capture.load(p + "c" + fr), gfx)
        objs = L.objects(ob); ox, oy = -64, -16
        fo = [o for o in objs if lo <= o["code"] <= hi]; no = [o for o in objs if not (lo <= o["code"] <= hi)]
        f1, m1, _ = render(fo, tiles, pal, ox, oy, None, ci, bank); other, mo, _ = render(no, tiles, pal, ox, oy, None, ci, bank)
        match = (np.abs(f1.astype(int) - still.astype(int)).sum(2)[m1] < 24).mean()
        base = bg.copy(); base[mo] = other[mo]; ys, xs = np.nonzero(m1); box = (xs.min(), ys.min(), xs.max(), ys.max())
        row = []; info = []
        for vlab, v in VARIANTS:
            if v is None: out = still.copy(); n = 0
            else:
                key = (ci, v)
                if key not in plans: plans[key] = P.plan(ci, dict(P.RULES["tiers"][v[0]]), "A", v[1], v[2])
                f2, m2, n = render(fo, tiles, pal, ox, oy, plans[key], ci, bank)
                out = still.copy(); out[m1] = base[m1]; out[m2] = f2[m2]
            Image.fromarray(out).resize((768, 448), Image.NEAREST).save("%s/%s_%s_v%d.png" % (outdir, name, lab.split(":")[-1].strip().replace(" ", "-"), len(row)))
            row.append(out); info.append((vlab, n))
        report.append(dict(fighter=name, pose=lab, frame=fr, objects=len(fo), match=round(float(match), 3), shrunk_blocks_per_variant=info))
        print(name, lab, "objects", len(fo), "match %.3f" % match, [n for _, n in info], flush=True)
        rows.append(row)
        x0, y0, x1, y1 = max(0, box[0] - 8), max(0, box[1] - 8), min(384, box[2] + 8), min(224, box[3] + 8)
        crops.append((name, lab, [Image.fromarray(o[y0:y1, x0:x1]).resize(((x1 - x0) * 3, (y1 - y0) * 3), Image.NEAREST) for o in row]))
    json.dump(report, open(outdir + "/report.json", "w"), indent=1)
    W, H = 384, 224; sheet = Image.new("RGB", (len(VARIANTS) * W, len(rows) * H))
    for r, row in enumerate(rows):
        for c, o in enumerate(row): sheet.paste(Image.fromarray(o), (c * W, r * H))
    sheet.save(outdir + "/contact.png")
    for name, lab, cs in crops:
        cw = sum(c.size[0] for c in cs) + 6 * len(cs); ch = max(c.size[1] for c in cs) + 14
        sh = Image.new("RGB", (cw, ch), (255, 0, 255)); x = 0; dr = ImageDraw.Draw(sh)
        for (vlab, _), c in zip(VARIANTS, cs): sh.paste(c, (x, 14)); dr.text((x + 2, 1), vlab[:34], fill=(255, 255, 255)); x += c.size[0] + 6
        sh.save("%s/crops_%s_%s.png" % (outdir, name, lab.split(":")[-1].strip().replace(" ", "-")))
