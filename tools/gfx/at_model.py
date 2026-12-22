#!/usr/bin/env python3
"""arttier lane (MODELLED): CD streaming of the hyper group and the cart page sums of the tiers.
Usage: at_model.py <groups.json> <events.json> <deflate.json> <out.json>
Inputs: at_groups.py (proved hyper-only art and first-draw curve, MEASURED), at_events.py (intro, win lead, MEASURED), at_deflate.py (HOST ratio).
Assumptions (not console numbers): CD 2x = 300 KB/s = 5 KB per 60 Hz frame; seek 150 or 400 ms = 9 or 24 frames; the Saturn CD block buffer holds about 200 sectors
of 2,048 bytes (400 KB) and a block read out of it by SCU DMA at 2 MB/s (33 KB a frame) is ASSUMED; the cart is a writable 4 MB RAM cart."""
import sys, json
G = json.load(open(sys.argv[1])); EV = json.load(open(sys.argv[2])); DF = json.load(open(sys.argv[3])); outj = sys.argv[4]
KBF = 300 / 60.0          # KB per frame from the disc
DMA = 2048 / 60.0         # KB per frame out of the CD block buffer (ASSUMED 2 MB/s)
def need(cum, o):         # KB of the group needed by offset o (frames after the last button)
    k = 0.0
    for off, kb in cum:
        if off <= o: k = kb
        else: break
    return k
def lateness(cum, total, seek, rate, lead=0):
    """frames from the last button during which a tile of the group is missing, and the worst fraction missing"""
    if not cum: return 0, 0.0
    late = 0; worst = 0.0
    last = cum[-1][0]
    for o in range(0, last + 1):
        loaded = max(0.0, (o + lead - seek) * rate)
        n = need(cum, o)
        if n > loaded + 1e-9:
            late += 1; worst = max(worst, (n - loaded) / n)
    return late, worst
out = {"cd": {}}
for ci, g in G.items():
    if ci.startswith("_") or not g.get("cum"): continue
    row = {}
    for seek, nm in ((9, "150ms"), (24, "400ms")):
        row["cold_" + nm] = lateness(g["cum"], g["stream_kb"], seek, KBF)
        row["motion_lead30_" + nm] = lateness(g["cum"], g["stream_kb"], seek, KBF, lead=30)
        row["tag_lead39_" + nm] = lateness(g["cum"], g["stream_kb"], seek, KBF, lead=39)
    row["cdbuf_parked"] = lateness(g["cum"], g["stream_kb"], 0, DMA)
    out["cd"][g["name"]] = row
json.dump(out, open(outj, "w"), indent=1)
for n, r in out["cd"].items(): print(n, r)
