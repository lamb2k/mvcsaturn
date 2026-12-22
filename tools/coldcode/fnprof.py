#!/usr/bin/env python3
"""fnprof.py NM.txt RUNDIR [RUNDIR...] --out heat.json  (lane coldcode, RUNTIME 66)
Per symbol heat of Ymir runs (MODELLED-YMIR): x = instructions executed in the profile window, p = penalty cycles of the model charged to the symbol's addresses,
f = instruction cache line fills at its addresses (IF lines), e = executions of the first instruction (entries), each by CPU class (0 master tick, 1 slave, 2 master
vblank handler, 3 idle spin). NM.txt = `nm -S -n rt.elf`. Result {sym: {"a": addr, "s": size, "x": [..], "p": [..], "f": [..], "e": [..]}} summed over the run dirs.
Symbols are layout independent (f_xxxx = the lifted function at 68000 address xxxx), so runs of several layouts can be merged by name."""
import argparse, bisect, json

ap = argparse.ArgumentParser()
ap.add_argument("nm"); ap.add_argument("runs", nargs="+"); ap.add_argument("--out", required=True)
a = ap.parse_args()
L = []
for l in open(a.nm):
    p = l.split()
    if len(p) == 4 and p[2] in "tT":
        L.append((int(p[0], 16), int(p[1], 16), p[3]))
L.sort(); A = [x[0] for x in L]
H = {}
def slot(addr):
    i = bisect.bisect(A, addr) - 1
    if i < 0: return None, 0
    ad, sz, n = L[i]
    if sz and addr >= ad + sz: return None, 0     # past the symbol: padding or data
    return H.setdefault(n, {"a": ad, "s": sz, "x": [0] * 4, "p": [0] * 4, "f": [0] * 4, "e": [0] * 4}), ad
for r in a.runs:
    for l in open(r + "/hwprof_run.txt", errors="ignore"):
        if l[0] == "P" and l[1] == " ":
            _, c, ad, e, pen = l.split(); c = int(c); ad = int(ad, 16)
            h, st = slot(ad)
            if h:
                h["x"][c] += int(e); h["p"][c] += int(pen)
                if ad == st: h["e"][c] += int(e)
        elif l.startswith("IF "):
            _, c, ad, n = l.split(); c = int(c)
            h, _ = slot(int(ad, 16))
            if h: h["f"][c] += int(n)
json.dump(H, open(a.out, "w"))
print(len(H), "symbols with heat")
