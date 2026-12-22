#!/usr/bin/env python3
"""Scene blobs for the diagnostic scene mode of saturn/gfx/sat_gfx.c (-DSAT_GFX_SCENES). A scene is one captured MAME frame (tools/gfx/cap.lua with GC_VRAM=1):
the object bank that best explains the MAME still (both banks scored at the proved shift), the CPS palette and the three scroll map pages as the game had them.
Blob (big endian): 'SCEN', u8 mode, u8 stage, u16 0, 64 x u16 CPS-A/B registers (IOIMG 0x100..0x17f), 3072 x u16 palette, 3 x 16 KB map pages (scroll 1, 2, 3), 8 KB object bank.
usage: scene_build.py CAPDIR OUTDIR FRAME...      writes OUTDIR/sceneN.bin and scenes.json (frame, bank, score)"""
import json, os, struct, sys
import numpy as np
from PIL import Image
sys.argv_saved = sys.argv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "geom.py")).read().replace("\nmain()\n", "\n")
exec(src)

d, out = sys.argv_saved[1], sys.argv_saved[2]
os.makedirs(out, exist_ok=True)
meta = []
for n, fr in enumerate(int(x) for x in sys.argv_saved[3:]):
    palb = np.fromfile(f"{d}/pal_{fr:05d}.bin", np.uint8).reshape(-1, 3).astype(np.uint32)
    pal = (palb[:, 0] << 16) | (palb[:, 1] << 8) | palb[:, 2]
    img = np.asarray(Image.open(f"{d}/snap/full_{fr:05d}.png").convert("RGB")).astype(np.uint32)
    shot = (img[..., 0] << 16) | (img[..., 1] << 8) | img[..., 2]
    best = None
    for bank in (1, 2):
        raw = open(f"{d}/obj{bank}_{fr:05d}.bin", "rb").read()
        cv = sprite_pixels(objects(raw), pal, False)
        ok = tot = 0
        for (X, Y), (c, f) in cv.items():
            x, y = (X - 64) & 0x3ff, (Y - 16) & 0x3ff
            if x < 384 and y < 224:
                tot += 1; ok += shot[y, x] == c
        sc = ok / max(tot, 1)
        if best is None or sc > best[0]: best = (sc, bank, raw)
    sc, bank, raw = best
    regs_txt = open(f"{d}/regs_{fr:05d}.txt").read().split("\n")
    ra = [int(x, 16) for x in regs_txt[0].split()[1:]]; rb = [int(x, 16) for x in regs_txt[1].split()[1:]]
    regs = (ra + [0] * 32)[:32] + (rb + [0] * 32)[:32]
    last = regs_txt[2].split()   # mode 0008 stage 02/01 gamef 0b48
    mode, stage = int(last[1], 16), int(last[3].split("/")[0], 16)
    vram = np.fromfile(f"{d}/vram_{fr:05d}.bin", np.uint8)
    pbase = ((ra[5] << 8) & 0x3ffff)
    palw = vram[pbase:pbase + 6144]
    maps = b"".join(bytes(vram[((ra[1 + L] << 8) & 0x3ffff):((ra[1 + L] << 8) & 0x3ffff) + 0x4000]) for L in range(3))
    blob = b"SCEN" + bytes([mode & 0xff, stage & 0xff, 0, 0]) + struct.pack(">64H", *regs) + bytes(palw) + maps + raw
    open(f"{out}/scene{n}.bin", "wb").write(blob)
    meta.append(dict(n=n, frame=fr, bank=bank, score=round(sc, 4), mode=mode, stage=stage, bytes=len(blob)))
    print(meta[-1], flush=True)
json.dump(meta, open(f"{out}/scenes.json", "w"), indent=1)
