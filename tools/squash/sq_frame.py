#!/usr/bin/env python3
"""squash lane (2026-11-17): rebuild one MAME frame from its parts so a squash method can be applied to each part.
Input: a cap.lua capture (GC_VRAM=1): obj1_/obj2_ (both object banks), pal_, regs_, vram_ and the still full_*.png.
Output (HOST, host reference renderer of the CPS2 picture, checked against the still):
  bg      (224, 384, 3) the three scroll layers over the backdrop colour (tools/stages/cps2layers.py reference renderer)
  objs    list of objects: block origin (screen x, y), pens (16 ny, 16 nx; 0 transparent, 1..15 = pen + 1), palette group, flips
  sprites (224, 384, 3) + mask: the objects composed in list order (last on top), as fit_look.render does
  check   share of pixels where bg + sprites equals the still
Needs env: AW_TILES (sprite tile array, tiles.npy), STG_GFX (scroll gfx region).  No game data is written by this file."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gfx")); sys.path.insert(0, os.path.join(HERE, "..", "stages"))
import numpy as np
from PIL import Image
import fit_look as L, cps2layers as C

_gfx = None; _tiles = None
def gfx():
    global _gfx
    if _gfx is None: _gfx = C.Gfx()
    return _gfx
def tiles():
    global _tiles
    if _tiles is None: _tiles = np.load(os.environ["AW_TILES"], mmap_mode="r")
    return _tiles

def objects(obj_bin):
    """object RAM (both banks of MAME 0.289 end the list with a 0x8000 word in y, or attr high byte 0xff) -> objects as fit_look.objects, list order"""
    import numpy as np
    w = np.frombuffer(obj_bin, dtype=">u2"); out = []
    for i in range(0, len(w) - 3, 4):
        xw, yw, code, attr = (int(v) for v in w[i:i + 4])
        if yw == 0x8000 or (attr & 0xff00) == 0xff00: break
        if attr & 0x80: xw, yw = xw + 0x40, yw + 0x10   # object flagged "relative to the visible area" (as dsim.c / the Saturn draw path)
        out.append(dict(i=i // 4, x=xw & 0x3ff, y=yw & 0x3ff, code=code + ((yw & 0x6000) << 3), nx=((attr >> 8) & 15) + 1, ny=((attr >> 12) & 15) + 1,
                        fx=(attr >> 5) & 1, fy=(attr >> 6) & 1, pal=attr & 31, xw=xw, attr=attr))
    return out

class Frame:
    def __init__(self, d, fr, objfr=None):
        """fr: capture frame number text (5 digits); objfr: frame whose object RAM was displayed in the still (default fr minus 1: MAME draws the list buffered at the last vblank)"""
        if objfr is None: objfr = "%05d" % (int(fr) - 1)
        self.d, self.fr = d, fr; p = f"{d}/"
        import shutil
        for a, b in (("vram_%s.bin", "c%s_vram.bin"), ("pal_%s.bin", "c%s_pal.bin")):
            if not os.path.exists(p + b % fr): shutil.copy(p + a % fr, p + b % fr)
        if not os.path.exists(p + "c%s_regs.txt" % fr):   # cap.lua appends a "mode ... stage ..." line that Capture.load does not read
            open(p + "c%s_regs.txt" % fr, "w").write("".join(l for l in open(p + "regs_%s.txt" % fr) if l.startswith("cps_")))
        self.pal = np.frombuffer(open(p + "pal_%s.bin" % fr, "rb").read(), np.uint8).reshape(-1, 3)
        self.cap = C.Capture.load(p + "c" + fr)
        self.still = np.array(Image.open(f"{d}/snap/full_{fr}.png" if os.path.exists(f"{d}/snap/full_{fr}.png") else f"{d}/full_{fr}.png").convert("RGB"))
        self.banks = [objects(open(p + f"obj{b}_{objfr}.bin", "rb").read()) for b in (1, 2)]
        self.bg = C.render_reference(self.cap, gfx())
        self.bank = None
    def draw_objs(self, objs, ox=-64, oy=-16):
        return L.render(objs, tiles(), self.pal, ox, oy)
    def pick_bank(self):
        best = None
        for b in (0, 1):
            for rev in (False, True):
                objs = self.banks[b][::-1] if rev else self.banks[b]
                cv, mk = self.draw_objs(objs)
                comp = self.bg.copy(); comp[mk] = cv[mk]
                sc = float((np.abs(comp.astype(int) - self.still.astype(int)).sum(2) < 24).mean())
                if best is None or sc > best[0]: best = (sc, b, rev)
        self.bank, self.rev = best[1], best[2]; self.check = best[0]
        return best
    @property
    def objs(self): return self.banks[self.bank][::-1] if self.rev else self.banks[self.bank]


def layers_of(F):
    """the scroll layers separately, bottom to top as the layer control orders them: [(0, None, None) marks the sprite position, (n, rgb (224,384,3), mask)]; backdrop = palette 0xbff"""
    cap, g = F.cap, gfx(); out = []
    other = cap.other()
    for lay in cap.order():
        if lay == 0: out.append((0, None, None)); continue
        Ln = lay - 1
        if not cap.enabled(Ln): continue
        s = C.SIZE[Ln]; n = 64 * s
        pens, grp = C.layer_pens(cap, g, Ln)
        sx, sy = cap.scroll(Ln)
        ys = (np.arange(224) + 16 + sy) % n
        rgb = np.zeros((224, 384, 3), np.uint8); mk = np.zeros((224, 384), bool)
        for y in range(224):
            extra = 0
            if Ln == 1 and cap.rowscroll_on(): extra = cap.w[other + ((y + 16 + cap.a[16]) & 0x3ff)]
            xs = (np.arange(384) + 64 + sx + extra) % n
            p = pens[ys[y], xs]; gg = grp[ys[y], xs].astype(np.int32) + C.LAYER_PAL[Ln]
            rgb[y] = cap.pal[gg * 16 + p]; mk[y] = p != 15
        out.append((lay, rgb, mk))
    return out

if __name__ == "__main__":
    d = sys.argv[1]
    for fr in sys.argv[2:]:
        F = Frame(d, fr); print(fr, "bank/match", F.pick_bank(), "objs", len(F.objs))
