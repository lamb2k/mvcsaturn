#!/usr/bin/env python3
"""Placement gate (docs/notes/CONSERVATIVE-BUDGET.md rule 1): every function of the busy set (tools/build/heat.py busy.txt, the functions that make up 99.9 percent of the executed
instructions of the busiest frames) must sit in high work RAM (0x06000000..0x060fffff) in the built image. Also reports tier B (steady, ran in at least 1 percent of a route's frames)
and where every tier's code went (high RAM, low RAM, cart), in KB.
usage: placegate.py --elf rt.elf --heat DIR(heat.py output) [--json out.json]     env: JO (joengine, for nm)
exit 0 = gate passes, 1 = busy functions outside high RAM (the shortfall in KB is printed)"""
import argparse, json, os, pathlib, subprocess, sys

ap = argparse.ArgumentParser()
ap.add_argument("--elf", required=True)
ap.add_argument("--heat", required=True)
ap.add_argument("--list", default=None, help="the image's function list: functions not in it are stubs (f_unhandled), not code, and count as absent")
ap.add_argument("--json", default=None)
a = ap.parse_args()
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
sym = {}
for l in subprocess.run([NM, "-S", a.elf], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 4 and p[3].startswith("_f_") and all(c in "0123456789abcdef" for c in p[3][3:]) and p[2] in "TtWw":
        sym[int(p[3][3:], 16)] = (int(p[0], 16), int(p[1], 16))
if a.list:
    inlist = {int(x, 16) for x in pathlib.Path(a.list).read_text().split()}
    sym = {k: v for k, v in sym.items() if k in inlist}
heat = json.load(open(pathlib.Path(a.heat) / "heat.json"))
busy = {int(x, 16) for x in (pathlib.Path(a.heat) / "busy.txt").read_text().split()}


def region(addr):
    if 0x06000000 <= addr < 0x06100000:
        return "high"
    if 0x00200000 <= addr < 0x00300000:
        return "low"
    if 0x02400000 <= addr < 0x02800000:
        return "cart"
    return "other"


rows = {}
for tier in "ABCD":
    r = dict(high=[0, 0], low=[0, 0], cart=[0, 0], other=[0, 0], absent=[0, 0])
    for k, v in heat.items():
        if v["tier"] != tier:
            continue
        fn = int(k, 16)
        if fn not in sym:
            continue          # not in this image's list
        reg = region(sym[fn][0])
        r[reg][0] += 1
        r[reg][1] += sym[fn][1]
    rows[tier] = r
out = [fn for fn in busy if fn in sym and region(sym[fn][0]) != "high"]
absent = [fn for fn in busy if fn not in sym]
short = sum(sym[fn][1] for fn in out)
print("tier  high RAM (n, KB)   low RAM    cart")
for t in "ABCD":
    r = rows[t]
    print(f"{t}   " + "   ".join(f"{r[g][0]:5d} {r[g][1] / 1024:7.1f}" for g in ("high", "low", "cart")))
print(f"busy set {len(busy)} functions, {len(busy) - len(absent)} in this image, {len(absent)} not in the image's list")
if out:
    print(f"GATE FAIL: {len(out)} busy functions outside high RAM, shortfall {short / 1024:.1f} KB: " + " ".join(f"{fn:x}" for fn in sorted(out)))
else:
    print("GATE PASS: zero busy-set functions outside high RAM" + (f" ({len(absent)} busy functions are not in this image's list: {' '.join(f'{x:x}' for x in sorted(absent))})" if absent else ""))
if a.json:
    json.dump(dict(rows=rows, outside=sorted(out), absent=sorted(absent), shortfall_bytes=short), open(a.json, "w"))
sys.exit(1 if out else 0)
