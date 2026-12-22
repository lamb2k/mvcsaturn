#!/usr/bin/env python3
"""CPS-A/B register timeline from capture.lua's regw.txt, and the per-picture raster segments MAME draws with.

The game rewrites the scroll and layer registers twice a frame: once in vblank (the first set) and once from the CPS2 raster interrupt
(CPS-B word 8, byte 0x10, holds the line V). MAME draws a picture in partial updates: rows 0..V-16 with the registers as they were when
the interrupt fired (before the handler's writes), the rest with the registers at the end of the frame. Measured on stage 9 (STAGES.md,
stages2 section): with V forced to 200 the first set covers exactly rows 0..184, from row 185 the second set. A second raster line
(CPS-B word 9) is handled the same way. Lines outside the visible area (below 16 or above 239, e.g. the value 0x106) mean no split.

regw.txt line: "<picture> <raster line> <address hex> <data hex>", only changes of a register word are logged. The picture number is the
frame counter MAME's frame notifier had when the picture was finished (the same number the cap_NNNNN files carry).
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

A_BASE, B_BASE = 0x804100, 0x804140
VIS_TOP, VIS_H = 16, 224


class Timeline:
    """Replays regw.txt. state_after(k) = (a, b) after all writes labelled <= k (the end-of-picture state)."""

    def __init__(self, path):
        self.events = {}            # picture -> list of (line, addr, data) in log order
        for ln in open(path):
            t = ln.split()
            if len(t) != 4:
                continue
            k = int(t[0])
            self.events.setdefault(k, []).append((float(t[1]), int(t[2], 16), int(t[3], 16)))
        self.first = min(self.events) if self.events else 0
        self.last = max(self.events) if self.events else -1
        self._state = {}            # cache: picture -> (a, b) end state
        self._cur = ([0] * 32, [0] * 32)
        self._next = self.first

    @staticmethod
    def _apply(state, ev):
        a, b = state
        _, addr, data = ev
        if A_BASE <= addr < A_BASE + 64:
            a[(addr - A_BASE) >> 1] = data
        elif B_BASE <= addr < B_BASE + 64:
            b[(addr - B_BASE) >> 1] = data

    def end_state(self, k):
        """Registers at the end of picture k (what the cap_NNNNN_regs.txt dump holds)."""
        while self._next <= k:
            for ev in self.events.get(self._next, []):
                self._apply(self._cur, ev)
            self._state[self._next] = (list(self._cur[0]), list(self._cur[1]))
            self._next += 1
        return self._state[k]

    def segments(self, k):
        """-> list of (row0, row1, a, b): rows [row0, row1) of picture k are drawn with registers a (CPS-A words), b (CPS-B words)."""
        if k <= self.first:
            raise KeyError("picture %d is before the log starts" % k)
        start = self.end_state(k - 1)
        a, b = list(start[0]), list(start[1])
        evs = self.events.get(k, [])
        # raster lines come from CPS-B words 8 and 9 as they stand when the visible area starts (all writes before line 16 or after 200)
        pre = [e for e in evs if e[0] >= VIS_TOP + VIS_H or e[0] < VIS_TOP]
        for e in pre:
            self._apply((a, b), e)
        splits = []
        for w in (8, 9):
            line = b[w] & 0x1ff
            if VIS_TOP <= line < VIS_TOP + VIS_H:
                splits.append(line)
        splits = sorted(set(splits))
        vis = [e for e in evs if VIS_TOP <= e[0] < VIS_TOP + VIS_H]
        segs = []
        row0 = 0
        cur = (list(a), list(b))
        i = 0
        for line in splits:
            while i < len(vis) and vis[i][0] < line:
                self._apply(cur, vis[i])
                i += 1
            r1 = line - (VIS_TOP - 1)         # rows 0..line-16 inclusive
            if r1 > row0:
                segs.append((row0, r1, list(cur[0]), list(cur[1])))
                row0 = r1
        while i < len(vis):
            self._apply(cur, vis[i])
            i += 1
        segs.append((row0, VIS_H, list(cur[0]), list(cur[1])))
        return segs

    def video_ctl_values(self):
        """All values word 17 of CPS-A ever took (bit 0 = row scroll on) and the pictures it was seen on."""
        out = {}
        for k, evs in self.events.items():
            for _, addr, data in evs:
                if addr == A_BASE + 2 * 17:
                    out.setdefault(data, []).append(k)
        return out


if __name__ == "__main__":
    tl = Timeline(sys.argv[1])
    k = int(sys.argv[2])
    for s in tl.segments(k):
        print(s[0], s[1], [hex(x) for x in s[2][:20]], hex(s[3][19]))
