#!/usr/bin/env python3
"""Per-stage census from capture.sh evidence: which tiles and map cells each layer uses, how the maps change over the fight,
layer-control / scroll ranges, priority-mask words, row-scroll flag. Writes census.json (outside git) and prints a summary.

usage: census.py [stage ...]   (default all 12). Reads $STG_WORK/runs/st_N/{vram_*.bin,regs_*.txt,cap_*,series.txt}.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2layers as C

W = os.environ["STG_WORK"]


def norm(p):
    return p.replace(chr(92), "/")


def main(argv):
    stages = [int(x) for x in argv] or list(range(12))
    out = {}
    for st in stages:
        d = "%s/runs/st_%d" % (W, st)
        vr = sorted(norm(p) for p in glob.glob(d + "/vram_*.bin")) + sorted(norm(p) for p in glob.glob(d + "/cap_*_vram.bin"))
        # map snapshots per layer
        maps = [[], [], []]
        regs_seen = collections.defaultdict(set)
        for f in vr:
            v = open(f, "rb").read()
            w = np.frombuffer(v, dtype=">u2")
            rf = f.replace("_vram.bin", "_regs.txt") if "cap_" in f else f.replace("vram_", "regs_").replace(".bin", ".txt")
            a = None
            if "cap_" in f:
                for ln in open(rf):
                    t = ln.split()
                    if t[0] == "cps_a":
                        a = [int(x, 16) for x in t[1:]]
            else:
                a = [int(x, 16) for x in open(rf).read().split()]
            for L in range(3):
                base = (((a[1 + L] << 8) & 0x3ffff) & ~0x3fff) >> 1
                maps[L].append(w[base:base + 8192].copy())
                regs_seen["base%d" % L].add(a[1 + L])
        layers = []
        for L in range(3):
            m = np.stack(maps[L])  # (n, 8192)
            ent = m.reshape(len(m), 4096, 2)
            codes = ent[:, :, 0]
            attrs = ent[:, :, 1]
            changed = (ent[1:] != ent[:-1]).any(axis=2).sum(axis=1) if len(m) > 1 else np.array([0])
            used = set()
            for code in np.unique(codes):
                used.add(int(code))
            layers.append(dict(snapshots=len(m), union_codes=len(used), map_changes_max=int(changed.max()),
                               map_changes_mean=float(changed.mean()), ever_nonzero_cells=int(((codes != 0) | (attrs != 0)).any(axis=0).sum()),
                               attr_groups=sorted({int((a >> 7) & 3) for a in np.unique(attrs)}),
                               pal_groups=len({int(a & 0x1f) for a in np.unique(attrs)})))
        ser = collections.defaultdict(set)
        sx = [[], [], []]
        sy = [[], [], []]
        for ln in open(d + "/series.txt"):
            t = ln.split()
            i = t.index("B")
            a = t[2:i]
            b = t[i + 1:]
            ser["layer_ctl"].add(b[19])
            for k in (20, 21, 22, 23):
                ser["prio%d" % k].add(b[k])
            ser["video_ctl"].add(a[17])
            ser["rowofs"].add(a[16])
            ser["b8_9"].add(b[8] + "/" + b[9])
            for L in range(3):
                sx[L].append(int(a[6 + 2 * L], 16))
                sy[L].append(int(a[7 + 2 * L], 16))
        out[st] = dict(layers=layers, bases=sorted(map(hex, set().union(*[regs_seen[k] for k in regs_seen]))),
                       series={k: sorted(v) for k, v in ser.items()},
                       scroll=[dict(x=[min(sx[L]), max(sx[L])], y=[min(sy[L]), max(sy[L])]) for L in range(3)], dumps=len(vr))
        print(st, "dumps", len(vr), [(l["union_codes"], l["map_changes_max"], l["pal_groups"], l["attr_groups"]) for l in layers],
              "ctl", out[st]["series"]["layer_ctl"], "vc", out[st]["series"]["video_ctl"], "prio", out[st]["series"]["prio20"],
              flush=True)
    json.dump(out, open(W + "/census.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
