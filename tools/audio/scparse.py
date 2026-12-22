#!/usr/bin/env python3
"""Parse the 68000 -> QSound shared-RAM write log (sc.txt: 'frame addr data', from tools/fit/probe.lua with FIT_SC=1)
into command events, and the Z80 key-on log (qs.txt, FIT_QS=1) into voice key-ons.
Host tool, no game bytes. Tier: MAME taps."""
import sys, collections

def load_sc(path):
    """-> list of (frame, byteaddr_offset, value) with offset from 0x618000, data duplicated bytes collapsed to a byte"""
    out = []
    for l in open(path):
        f, a, d = l.split()
        a = int(a, 16) - 0x618000
        d = int(d, 16)
        out.append((int(f), a, d))
    return out

def commands(sc):
    """A command event = the word at offset 2 changes to non-zero. Snapshot of the other non-zero words is attached."""
    state = {}
    ev = []
    for f, a, d in sc:
        prev = state.get(a, 0)
        state[a] = d
        if a == 2 and d != 0 and prev != d:
            snap = {k: v for k, v in state.items() if v and k != 2 and k < 0x20}
            ev.append((f, d & 0xff, snap))
    return ev

def load_qs(path):
    """QSound key-ons: (frame, ch, bank, start, loop, end, pitch). audio3: bank pairing corrected (qsparse.py; the bank register of channel c is at block c-1)."""
    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import qsparse
    return [(f, ch, b, s, lp, e, p) for (f, ch, b, s, lp, e, p, v) in qsparse.keyons(path)]
