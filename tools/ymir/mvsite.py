#!/usr/bin/env python3
"""mvsite.py RUN NM [--md]: the wait sites of the master in the fight window (lane nowait, RUNTIME 77; MODELLED-YMIR). Runs made with MV_PCSAMP=20000 (patched Ymir: M lines every 20,000 master cycles, see tools/ymir/README.md)
on a -DSAT_WLOG2 image. A site = the function the master PC samples sit in while it is masked (sr mask 0xf): mvc_rfx holds the granule fill wait (fl_io, inlined) and the ROM piece wait of the read path, rom_fetch the piece load,
mvc_ovl_call the code group load (ovl_load, ovl_pend_drain inlined). Cycles = samples x the sample step (20,000); counts of waits from the wait log (kinds as mvstall.py)."""
import sys, os, re, bisect, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvan, mvgt, mvstall
F = 477273.0
run = sys.argv[1].rstrip("/"); nmf = sys.argv[2]; md = "--md" in sys.argv
syms = sorted((int(l.split()[0], 16), l.split()[2]) for l in open(nmf) if len(l.split()) == 3 and l.split()[1] in "tT"); ad = [s[0] for s in syms]
def sym(pc):
    i = bisect.bisect_right(ad, pc) - 1
    return syms[i][1] if i >= 0 and pc - syms[i][0] < 0x4000 else "?"
V, P = mvan.parse(run + "/mv.log"); V = [v for v in V if v["vb"] > 0]
g, c = mvgt.readings(run)
i8 = next(i for i, v in enumerate(V) if v["mode"] == 8); c8 = V[i8]["clkM"]; vbe = g["end"][0]
ce = next(v for v in V if v["vb"] >= vbe)["clkM"]
cnt = collections.Counter(); n = 0; masked = 0; prev = None; step = 20000
for l in open(run + "/mv.log", errors="ignore"):
    if l.startswith("M "):
        m = re.match(r"M pc=([0-9A-F]+) sr=([0-9A-F]+) clk=(\d+)\s*vb=", l)
        if not m: continue
        clk = int(m.group(3))
        if prev is not None and 0 < clk - prev < 1000000: step = clk - prev
        prev = clk
        if c8 <= clk <= ce:
            n += 1; s = sym(int(m.group(1), 16)); cnt[s] += 1
            if int(m.group(2), 16) & 0xf0 == 0xf0: masked += 1
wl = mvstall.dump(run, "sat_wlog"); wn = mvstall.dump(run, "sat_wlog_n")
kinds = collections.Counter()
for i in range(min(wn[0], 512)):
    vb = wl[2 * i] >> 4
    if V[i8]["vb"] < vb <= vbe: kinds[mvstall.KIND[wl[2 * i] & 15]] += 1
win = (ce - c8) / F
sites = [("mvc_rfx", "_mvc_rfx"), ("rom_fetch", "_rom_fetch.constprop.0"), ("mvc_ovl_call", "_mvc_ovl_call"), ("mvc_opx_piece", "_mvc_opx_piece")]
row = {k: cnt.get(v, 0) for k, v in sites}
tot = sum(row.values())
print(("| %s | %.0f | " % (os.path.basename(run), win)) + " | ".join("%.0f" % (row[k] * step / F) for k, _ in sites) + (" | %.0f | %.1f%% | %d / %d / %d / %d |" % (tot * step / F, 100.0 * tot / max(1, n), kinds["rom_fetch"], kinds["ovl_load"] + kinds["ovl_pend_drain"], kinds["rom_drain"], kinds["opx_piece"])) if md else (os.path.basename(run), row, tot, n, dict(kinds)))
