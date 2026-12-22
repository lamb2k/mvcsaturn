#!/usr/bin/env python3
"""pcstall.py RUN NM [--thr 2.5] [--top 12]: PC samples of the master (M lines of mv.log, MV_PCSAMP cycles apart) inside each V interval over thr frames of the fight window.
MODELLED-YMIR. NM = a sh-elf-nm -n file of the image. Prints per stall the mask share and top functions, and totals."""
import sys, os, re, bisect, collections, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan, mvgt
F = 477273.0
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("nm"); ap.add_argument("--thr", type=float, default=2.5); ap.add_argument("--top", type=int, default=10); ap.add_argument("--list", action="store_true")
a = ap.parse_args(); run = a.run.rstrip("/")
syms = []
for l in open(a.nm):
    p = l.split()
    if len(p) == 3 and p[1] in "tTdDbBrR": syms.append((int(p[0], 16), p[2]))
syms.sort(); addrs = [s[0] for s in syms]
def sym(pc):
    i = bisect.bisect_right(addrs, pc) - 1
    return syms[i][1] if i >= 0 and pc - syms[i][0] < 0x20000 else "?%08x" % (pc >> 12 << 12)
V, P = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
g, c = mvgt.readings(run)
M = []; N = []
for l in open(run + "/mv.log", errors="ignore"):
    if l[0] in "MN" and l[1] == " ":
        m = re.match(r"([MN]) pc=([0-9A-F]+) sr=([0-9A-F]+) clk=(\d+)", l)
        if m: (M if m.group(1) == "M" else N).append((int(m.group(4)), int(m.group(2), 16), int(m.group(3), 16)))
mc = [x[0] for x in M]; nc = [x[0] for x in N]
print("master samples", len(M), "slave samples", len(N))
i8 = next(i for i, v in enumerate(V) if v["mode"] == 8); vbe = g["end"][0]
tot = collections.Counter(); totn = collections.Counter(); nstall = 0; lost = 0; masked = 0; allm = 0
rows = []
for i in range(i8 - 1, len(V) - 1):
    A, B = V[i], V[i + 1]
    if B["vb"] > vbe: break
    dt = (B["clkM"] - A["clkM"]) / F
    lo = bisect.bisect_left(mc, A["clkM"]); hi = bisect.bisect_left(mc, B["clkM"])
    s = M[lo:hi]
    if dt <= a.thr: continue
    nstall += 1; lost += dt - 1
    cn = collections.Counter(sym(x[1]) for x in s); mk = sum(1 for x in s if x[2] & 0xf0 == 0xf0)
    lo2 = bisect.bisect_left(nc, A["clkM"]); hi2 = bisect.bisect_left(nc, B["clkM"])
    cs = collections.Counter(sym(x[1]) for x in N[lo2:hi2])
    for k, v in cn.items(): tot[k] += v
    masked += mk; allm += len(s)
    rows.append((A["vb"], dt, len(s), mk, cn.most_common(3), cs.most_common(2)))
print("stalls", nstall, "frames lost %.0f" % lost, "samples", allm, "masked share %.2f" % (masked / max(1, allm)))
print("top master functions in stalls (share of samples):")
for k, v in tot.most_common(a.top): print("  %-40s %5.1f%%" % (k, 100.0 * v / max(1, allm)))
if a.list:
    for r in rows: print("vb %d %.1f fr samples %d masked %d  M:%s  S:%s" % (r[0], r[1], r[2], r[3], ",".join("%s*%d" % x for x in r[4]), ",".join("%s*%d" % x for x in r[5])))
# slave side of the same stalls, by the slave clock (clkS) of the V lines; the loader (boot.elf, 0x06004000 to 0x0600f000) is one bucket
ns = [x for x in N]
if ns:
    cs = collections.Counter(); n = 0
    for i in range(i8 - 1, len(V) - 1):
        A, B = V[i], V[i + 1]
        if B["vb"] > vbe: break
        if (B["clkM"] - A["clkM"]) / F <= a.thr: continue
        lo = bisect.bisect_left(nc, A["clkS"]); hi = bisect.bisect_left(nc, B["clkS"])
        for x in N[lo:hi]:
            pc = x[1]; cs["LOADER (GFS, CD block)" if 0x06004000 <= pc < 0x0600f000 else sym(pc)] += 1; n += 1
    print("slave in the stalls (%d samples):" % n)
    for k, v in cs.most_common(a.top): print("  %-40s %5.1f%%" % (k, 100.0 * v / max(1, n)))
