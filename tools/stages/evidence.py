#!/usr/bin/env python3
"""Loader for stages2 evidence runs ($STG_WORK/runs/st_s<stage>v<variant>/, written by capture.sh + capture.lua).

A run holds: regw.txt (register writes with the raster line), codes.txt (every (tile code, attribute) pair the game wrote into each 16 KB scroll RAM
page, read back at the end of the frame it changed in), mapstat.txt (per frame and page: writes, changed words, changed entries), episodes.txt (super
move / effect map episodes), cap_NNNNN_{vram,regs,pal}.bin/txt plus snap/cap_NNNNN.png (state and sprites-hidden MAME still), vram_<fs-150>.bin (scroll RAM
just before the fight, the stage's static map).
"""
from __future__ import annotations

import collections
import glob
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2layers as C
from regtimeline import Timeline

W = os.environ["STG_WORK"]


def norm(p):
    return p.replace(chr(92), "/")


def page_of(base_reg: int) -> int:
    """scroll RAM page (16 KB) a map base register value points at."""
    return (((base_reg << 8) & 0x3ffff) & ~0x3fff) >> 14


def pairs_of_entries(ent: np.ndarray):
    """(n, 2) uint16 entries -> set of (code, attr & 0x1ff)."""
    k = ent[:, 0].astype(np.int64) * 512 + (ent[:, 1] & 0x1ff)
    return {(int(x) >> 9, int(x) & 0x1ff) for x in np.unique(k)}


class Run:
    def __init__(self, d):
        self.dir = norm(d)
        self.tag = os.path.basename(self.dir)[3:]
        m = re.match(r"s(\d+)v(\d+)$", self.tag)
        self.stage, self.variant = (int(m.group(1)), int(m.group(2))) if m else (-1, 0)
        self.tl = Timeline(self.dir + "/regw.txt")
        self._pairs = None
        self.caps_all = sorted(int(f[-14:-9]) for f in (norm(p) for p in glob.glob(self.dir + "/cap_*_vram.bin")))
        seq = "%s/seqs/st_%s.txt" % (W, self.tag)
        self.fs = 0
        for ln in open(seq):
            t = ln.split()
            if len(t) >= 2 and t[1] == "mash":
                self.fs = int(t[0])
        self.dump0 = [norm(p) for p in glob.glob(self.dir + "/vram_*.bin") if int(norm(p)[-9:-4]) == self.fs + 60]
        # the fight scene: from 40 pictures after the fight start (the stage maps load at about +38) to the picture a scroll RAM page was rewritten in full
        self.scene_end = -1
        for ln in open(self.dir + "/codes.txt"):
            if ln.startswith("S "):
                self.scene_end = int(ln.split()[1])
        if self.scene_end < 0:
            self.scene_end = self.tl.last + 1
        self.win = (self.fs + 40, self.scene_end)
        self.caps = [c for c in self.caps_all if self.win[0] + 60 <= c < self.scene_end]

    # --- registers -------------------------------------------------------------------------------------------------
    def bases(self):
        """per layer: Counter of map base register values over the pictures from the fight start on."""
        out = [collections.Counter() for _ in range(3)]
        for k in range(max(self.win[0] + 5, self.tl.first + 1), self.win[1]):
            a, _ = self.tl.end_state(k)
            for L in range(3):
                out[L][a[1 + L]] += 1
        return out

    def normal_bases(self, frac=0.2):
        """per layer: set of base values held in at least frac of the pictures (the stage's own map pages)."""
        b = self.bases()
        return [{v for v, n in c.items() if n >= frac * sum(c.values())} for c in b]

    # --- tile coverage ---------------------------------------------------------------------------------------------
    def page_pairs(self):
        if self._pairs is None:
            self._pairs = {}
            for ln in open(self.dir + "/codes.txt"):
                t = ln.split()
                if t and t[0] == "K":
                    self._pairs[int(t[1])] = {(int(x) >> 9, int(x) & 0x1ff) for x in t[2:]}
        return self._pairs

    def cap_state(self, frame):
        return C.Capture.load("%s/cap_%05d" % (self.dir, frame))

    def static_maps(self):
        """capture states whose maps carry entries never rewritten after the tap started: the dump just before the fight and every cap."""
        out = []
        for f in self.dump0:
            v = open(f, "rb").read()
            a = [int(x, 16) for x in open(f.replace("vram_", "regs_").replace(".bin", ".txt")).read().split()]
            out.append(C.Capture(v, a, [0] * 32, bytes(3 * 3072)))
        for fr in self.caps:
            out.append(self.cap_state(fr))
        return out

    def layer_pairs(self, L, bases=None):
        """set of (code, attr) the layer's normal pages ever held: tap pairs on those pages plus the static dumps and caps."""
        bases = bases if bases is not None else self.normal_bases()[L]
        pages = {page_of(b) for b in bases}
        out = set()
        pp = self.page_pairs()
        for p in pages:
            out |= pp.get(p, set())
        for cap in self.static_maps():
            for b in bases:
                if cap.a[1 + L] == b or True:
                    base = (((b << 8) & 0x3ffff) & ~0x3fff) >> 1
                    ent = np.array(cap.w[base:base + 8192], dtype=np.uint16).reshape(4096, 2)
                    out |= pairs_of_entries(ent)
        return out

    # --- effect episodes ---------------------------------------------------------------------------------------------
    def episodes(self, gap=60):
        """effect episodes from episodes.txt, merged when the gap between two is under `gap` pictures (one move flickers between pages)."""
        eps = []
        cur = None
        for ln in open(self.dir + "/episodes.txt"):
            t = ln.split()
            if not t:
                continue
            if t[0] == "E":
                cur = dict(first=int(t[1]), last=int(t[2]), pages={int(x) for x in t[3].split(",") if x}, pairs={})
                eps.append(cur)
            elif t[0] == "K" and cur is not None:
                cur["pairs"][int(t[1])] = {(int(x) >> 9, int(x) & 0x1ff) for x in t[2:]}
        merged = []
        for e in eps:
            if merged and e["first"] - merged[-1]["last"] <= gap:
                m = merged[-1]
                m["last"] = e["last"]
                m["pages"] |= e["pages"]
                for p, s in e["pairs"].items():
                    m["pairs"].setdefault(p, set()).update(s)
                m["parts"] += 1
            else:
                e = dict(e)
                e["parts"] = 1
                e["pairs"] = {p: set(s) for p, s in e["pairs"].items()}
                merged.append(e)
        return merged

    # --- map change rate ---------------------------------------------------------------------------------------------
    def mapstat(self):
        """-> dict picture -> {page: (writes, changed_words, changed_entries)}"""
        out = {}
        for ln in open(self.dir + "/mapstat.txt"):
            t = ln.split()
            if len(t) == 5:
                out.setdefault(int(t[0]), {})[int(t[1])] = tuple(int(x) for x in t[2:])
        return out


def runs_of(stage, variants=None):
    out = []
    for d in sorted(norm(p) for p in glob.glob("%s/runs/st_s%d" % (W, stage) + "v*")):
        if os.path.exists(d + "/codes.txt") and os.path.exists(d + "/regw.txt"):
            r = Run(d)
            if variants is None or r.variant in variants:
                out.append(r)
    return out
