#!/usr/bin/env python3
"""CPS2 scroll-layer model: tile decode, tilemap walk, a host reference renderer of the three layers.

Written for the stages lane (MvC Saturn). The register and tilemap reading follows AvP's tools/extract_avspu_stage1.py
render_background (owner's own code, the AvP release-beta worktree), corrected and checked against MAME 0.289 mvscur1
layer-only stills. No game bytes live here: the graphics region (gfx.bin) is dumped by tools/fit/dumpregions.lua into the
lane work folder, outside git.

CPS2 facts used (all MAME 0.289, see docs/notes/STAGES.md for the evidence):
  cps_a word index: 1 scroll1 base, 2 scroll2 base, 3 scroll3 base, 4 "other" (row scroll) base, 5 palette base,
  6/7 scroll1 x/y, 8/9 scroll2 x/y, 10/11 scroll3 x/y, 16 row-scroll offset, 17 video control (bit 0 row scroll on,
  bits 1..3 layer-on gates for scroll1..3).  A base register r points at (r << 8) & 0x3ffff in the 192 KB gfxram.
  cps_b word 19 (byte 0x26): layer control. Bits 6..13 hold four 2-bit layer codes (0 sprites, 1..3 scroll n),
  bottom to top; bits 1..3 enable scroll1..3.
  Tilemaps: all three are 64x64 cells wrapped. scroll1 8x8 (512 px), scroll2 16x16 (1024), scroll3 32x32 (2048).
  Entry = two words: code, attribute. attribute bits 0..4 palette, 5 flip x, 6 flip y, 7..8 priority group.
  Screen window: 384x224 showing world x from scrollx + 64, y from scrolly + 16.
  Palette group of a layer: scroll1 0x20+pal, scroll2 0x40+pal, scroll3 0x60+pal (16 colours each); pen 15 transparent.
"""
from __future__ import annotations

import mmap
import os
import struct
from functools import lru_cache

import numpy as np

VIS_LEFT, VIS_TOP, VIS_W, VIS_H = 64, 16, 384, 224
SIZE = (8, 16, 32)
GFXRAM_SIZE = 0x30000


def load_gfx(path=None):
    path = path or os.environ.get("STG_GFX") or os.path.join(os.environ["STG_WORK"], "regions", "gfx.bin")
    f = open(path, "rb")
    return np.frombuffer(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ), dtype=np.uint8)


def _planes(raw4: np.ndarray) -> np.ndarray:
    """raw4: (..., 4) bytes (planes 0..3, one byte each) -> (..., 8) pens."""
    bits = np.unpackbits(raw4, axis=-1).reshape(raw4.shape[:-1] + (4, 8))  # (..., plane, x) msb first
    return (bits[..., 3, :] << 3 | bits[..., 2, :] << 2 | bits[..., 1, :] << 1 | bits[..., 0, :]).astype(np.uint8)


class Gfx:
    """Decodes scroll tiles to (h, w) pen arrays (0..15, 15 = transparent)."""

    def __init__(self, raw=None, s1_mode="blk"):
        self.raw = load_gfx() if raw is None else raw
        self.s1_mode = s1_mode
        self.base = 0x800000

    @lru_cache(maxsize=1 << 16)
    def tile(self, layer: int, code: int, half: int = 0) -> np.ndarray:
        """layer 0..2 (scroll 1..3); code = tilemap code."""
        r = self.raw
        if layer == 0:
            # 8x8: a 64 byte block holds a 16x8 pair, 8 bytes a row (left 4 bytes, right 4 bytes)
            m = self.s1_mode
            if m == "lin32":
                off = self.base + code * 32
                b = np.array(r[off:off + 32]).reshape(8, 4)
                return _planes(b)
            if m == "pair":
                blk, half = code >> 1, code & 1
            elif m == "pairrev":
                blk, half = code >> 1, (code & 1) ^ 1
            else:
                blk = code
            off = self.base + blk * 64
            b = np.full(64, 0xff, np.uint8) if off + 64 > len(r) else np.array(r[off:off + 64])
            b = b.reshape(8, 2, 4)[:, half, :]
            return _planes(b)
        if layer == 1:
            off = self.base + code * 128
            b = np.array(r[off:off + 128]) if off + 128 <= len(r) else np.full(128, 0xff, np.uint8)
            return _planes(b.reshape(16, 2, 4)).reshape(16, 16)
        off = self.base + code * 512
        b = np.array(r[off:off + 512]) if off + 512 <= len(r) else np.full(512, 0xff, np.uint8)
        # 32x32: rows of 16 bytes = four 8 px groups of 4 bytes
        return _planes(b.reshape(32, 4, 4)).reshape(32, 32)


class Capture:
    """One dumped frame: gfxram, cps_a, cps_b, palette (RGB bytes, 3072 pens)."""

    def __init__(self, vram: bytes, cps_a, cps_b, pal: bytes):
        self.vram = vram
        self.w = struct.unpack(">%dH" % (len(vram) // 2), vram)
        self.a = cps_a
        self.b = cps_b
        self.pal = np.frombuffer(pal, dtype=np.uint8).reshape(-1, 3)

    @staticmethod
    def load(prefix: str) -> "Capture":
        vram = open(prefix + "_vram.bin", "rb").read()
        rows = {}
        for ln in open(prefix + "_regs.txt"):
            t = ln.split()
            rows[t[0]] = [int(x, 16) for x in t[1:]]
        return Capture(vram, rows["cps_a"], rows["cps_b"], open(prefix + "_pal.bin", "rb").read())

    def base(self, layer: int) -> int:
        """word index into gfxram of the layer's tilemap."""
        return (((self.a[1 + layer] << 8) & 0x3ffff) & ~0x3fff) >> 1

    def other(self) -> int:
        return (((self.a[4] << 8) & 0x3ffff) & ~0x7ff) >> 1

    def scroll(self, layer: int):
        return self.a[6 + 2 * layer], self.a[7 + 2 * layer]

    @property
    def layer_control(self) -> int:
        return self.b[19]

    def order(self):
        """bottom to top, list of 0 (sprites) / 1..3"""
        lc = self.layer_control
        return [(lc >> s) & 3 for s in (6, 8, 10, 12)]

    def enabled(self, layer: int) -> bool:
        """layer 0..2. Both the cps_b enable bit and the cps_a gate must be on (AvP reading, MAME cps1_get_video_base)."""
        return bool(self.layer_control & (2 << layer)) and bool(self.a[17] & (2 << layer))

    def rowscroll_on(self) -> bool:
        return bool(self.a[17] & 1)

    def entry(self, layer: int, idx: int):
        b = self.base(layer) + idx * 2
        return self.w[b], self.w[b + 1]


def tile_index(layer: int, row: int, col: int) -> int:
    if layer == 0:
        return (row & 0x1f) + ((col & 0x3f) << 5) + ((row & 0x20) << 6)
    if layer == 1:
        return (row & 0x0f) + ((col & 0x3f) << 4) + ((row & 0x30) << 6)
    return (row & 0x07) + ((col & 0x3f) << 3) + ((row & 0x38) << 6)


def map_code(layer: int, code: int) -> int:
    return code & 0xffff


def tile_image(gfx: Gfx, layer: int, code: int, attr: int, col: int = 0) -> np.ndarray:
    """pens (h, w), flips applied."""
    t = gfx.tile(layer, map_code(layer, code), (col & 1) if (layer == 0 and gfx.s1_mode == "blkcol") else 0)
    if attr & 0x20:
        t = t[:, ::-1]
    if attr & 0x40:
        t = t[::-1, :]
    return t


def layer_pens(cap: Capture, gfx: Gfx, layer: int):
    """Whole-world pen and group-index planes for one layer: (pens, grp) arrays of (64*size)^2, pens 15 = transparent,
    grp = palette group (0x20+... added by caller via LAYER_PAL)."""
    s = SIZE[layer]
    n = 64 * s
    pens = np.full((n, n), 15, np.uint8)
    grp = np.zeros((n, n), np.uint8)
    for row in range(64):
        for col in range(64):
            code, attr = cap.entry(layer, tile_index(layer, row, col))
            img = tile_image(gfx, layer, code, attr, col)
            pens[row * s:(row + 1) * s, col * s:(col + 1) * s] = img
            grp[row * s:(row + 1) * s, col * s:(col + 1) * s] = attr & 0x1f
    return pens, grp


LAYER_PAL = (0x20, 0x40, 0x60)
OPAQUE_BOTTOM = False   # stages2 (all 12 stages, 1,128 frames): the backdrop colour (palette 0xbff) shows through a bottom layer pen 15; opaque-bottom gave 0.07 % on stage 11


def render_reference(cap: Capture, gfx: Gfx, world=None):
    """Host reference renderer of the CPS2 layers (hidden sprites) -> (224, 384, 3) uint8.  Background = pen of palette 0xbff.
    world: optional cache of layer_pens() per layer."""
    out = np.empty((VIS_H, VIS_W, 3), np.uint8)
    out[:] = cap.pal[0xbff]
    other = cap.other()
    first = True
    for lay in [x for x in cap.order() if x]:
        L = lay - 1
        if not cap.enabled(L):
            continue
        opaque, first = (first and OPAQUE_BOTTOM), False   # first stages lane reading: bottom layer opaque (pen 15 shows its palette colour). stages2: off, see below
        s = SIZE[L]
        n = 64 * s
        pens, grp = world[L] if world else layer_pens(cap, gfx, L)
        sx, sy = cap.scroll(L)
        ys = (np.arange(VIS_H) + VIS_TOP + sy) % n
        for y in range(VIS_H):
            extra = 0
            if L == 1 and cap.rowscroll_on():
                extra = cap.w[other + ((y + VIS_TOP + cap.a[16]) & 0x3ff)]
            xs = (np.arange(VIS_W) + VIS_LEFT + sx + extra) % n
            p = pens[ys[y], xs]
            g = grp[ys[y], xs].astype(np.int32) + LAYER_PAL[L]
            col = cap.pal[g * 16 + p]
            m = np.ones_like(p, bool) if opaque else p != 15
            out[y][m] = col[m]
    return out


def render_reference_segs(cap: Capture, gfx: Gfx, segs, world=None):
    """render_reference with raster segments [(row0, row1, cps_a words, cps_b words)] (regtimeline.Timeline.segments): MAME draws a picture in partial
    updates, each part with the registers in force when it is drawn (the CPS2 raster interrupt rewrites scrolls and layer control mid frame)."""
    world = world or [layer_pens(cap, gfx, L) for L in range(3)]
    out = np.empty((VIS_H, VIS_W, 3), np.uint8)
    pal = cap.pal.tobytes()
    for row0, row1, a, b in segs:
        sub = Capture(cap.vram, a, b, pal)
        out[row0:row1] = render_reference(sub, gfx, world)[row0:row1]
    return out
