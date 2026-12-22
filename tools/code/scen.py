#!/usr/bin/env python
"""Cycle scenarios for the busy tick (MODELLED). usage: scen.py TAG [TAG...]  (lift tags from measure.py, e.g. localO2 localO2flat)
Per fight-frame word fetches (MAME, idle scheduler loop excluded) -> 68000 instructions (start fetches, corrected for refetch after taken
transfers) -> SH-2 cycles (static mix of the owning function) x placement factor. Budget: 28.636 MHz / 59.63 Hz, one SH-2."""
import bisect, collections, glob, json, os, pathlib, sys, importlib.util
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"])
spec = importlib.util.spec_from_file_location("cfg", pathlib.Path(__file__).parent / "cfg68k.py")
cfg = importlib.util.module_from_spec(spec); spec.loader.exec_module(cfg)
D = json.load(open(OUT / "cfg_dyn.json"))
SEEN = {int(k, 16): v for k, v in D["seen"].items()}
ENT = sorted(D["funcs"])
CTRL = {"bra", "bsr", "jsr", "jmp", "rts", "rte", "rtr", "trap"}
mn = {a: cfg.base(cfg.insn(a).mnemonic) for a in SEEN}
BUD = 28_636_363 / 59.63
RUNS = {"R1": "run1", "R1m": "run2", "R3": "run3", "R4": "run4"}
def owner(a):
    i = bisect.bisect_right(ENT, a) - 1
    return ENT[i]
def corr_w(m):
    return 1.0 if m in CTRL else (0.5 if (m in {"beq","bne","bcc","bcs","bhi","bls","bge","blt","bgt","ble","bpl","bmi","bvc","bvs","bhs","blo"} or (m or "").startswith("db")) else 0.0)
def pct(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(len(xs) * p))]
for tag in sys.argv[1:]:
    G = json.load(open(OUT / "lift" / f"gate1_{tag}.json"))["rows"]
    pin = {int(k, 16): v["cyc"] / v["i68"] for k, v in G.items() if v["i68"]}
    print(f"\n### {tag}")
    allw, allc, allu = [], [], []
    for name, run in RUNS.items():
        cnt = {}
        for l in open(OUT / run / "counts.tsv"):
            a, n = l.split(); cnt[int(a, 16)] = int(n)
        up = sum(n for a, n in cnt.items() if a in SEEN)
        cor = up - sum(n * corr_w(mn[a]) for a, n in cnt.items() if a in SEEN)
        tot = sum(cnt.values())
        cyc_up = sum(n * pin.get(owner(a), 0) for a, n in cnt.items() if a in SEEN)
        b_up = cyc_up / up              # SH-2 cycles per counted instruction start
        b_cor = cyc_up / cor
        F = [l.split() for l in open(OUT / run / "frames.tsv")]
        w = [int(f[1]) for f in F if int(f[3]) == 8 and int(f[0]) > 3200]
        print(f"{name}: cycles/instr-start {b_up:.2f} (corrected-count basis {b_cor:.2f}); instr per fetched word {up / tot:.3f} upper, {cor / tot:.3f} corrected")
        for lab, p in (("p50", .5), ("p90", .9), ("p99", .99), ("max", 1.0)):
            ww = pct(w, p) if p < 1 else max(w)
            lo = ww * cyc_up / tot          # corrected-free: every counted start costs its function's mix (upper count)
            hi = lo
            lo2 = ww * (cor / tot) * b_cor  # same cycles, corrected count basis (== lo: cycles are measured per start, so equal by construction)
            print(f"   {lab}: {ww} fetches -> {lo:.0f} SH-2 cycles (x1.0) = {100 * lo / BUD:.0f}% of a frame; x1.6 {160 * lo / BUD:.0f}%, x2 {200 * lo / BUD:.0f}%, x3 {300 * lo / BUD:.0f}%")
    # exact busiest frames
    best = []
    for run in RUNS.values():
        for fn in glob.glob(str(OUT / run / "top_*.tsv")):
            h = open(fn).read().split("\n")
            _, fr, total, mode = h[0].split()
            cyc = up = cor = 0.0
            for l in h[1:]:
                if l:
                    a, n = l.split(); a = int(a, 16); n = int(n)
                    if a in SEEN:
                        c = n * pin.get(owner(a), 0); cyc += c; up += n; cor += n * (1 - corr_w(mn[a]))
            best.append((cyc, cor, up, run, int(fr)))
    best.sort(reverse=True)
    c, cor, up, run, fr = best[0]
    print(f"busiest exact frame {run} f{fr}: {up:.0f} instr starts (est. {cor:.0f} instructions), SH-2 {c:.0f} cycles x1.0 = {100 * c / BUD:.0f}% ; est-instructions basis (cycles scaled by corrected/upper) {100 * c * cor / up / BUD:.0f}%")
    print("  x1.6", f"{160 * c / BUD:.0f}%", "x2", f"{200 * c / BUD:.0f}%", "x3", f"{300 * c / BUD:.0f}%")

# --- instruction-cache cold-miss lower bound for the busiest frames (MODELLED). SH-2 cache 4 KB, 16-byte lines; fill 7 clocks from high
# work RAM, 56 from low work RAM (kit/skills/saturn-perf). Distinct code touched per frame / 16 B, each line filled once per frame at least.
print("\n### code touched per busiest frame and cold-fill cost (lower bound: each distinct line filled once per frame)")
G = json.load(open(OUT / "lift" / "gate1_localO2.json"))["rows"]
per = {int(k, 16): v["sh"] / v["i68"] for k, v in G.items() if v["i68"]}
rows = []
for run in RUNS.values():
    for fn in glob.glob(str(OUT / run / "top_*.tsv")):
        h = open(fn).read().split("\n")
        _, fr, total, mode = h[0].split()
        addrs = [int(l.split()[0], 16) for l in h[1:] if l]
        ins = [a for a in addrs if a in SEEN]
        byts = sum(per.get(owner(a), 4.0) for a in ins)
        fns = len({owner(a) for a in ins})
        rows.append((byts, len(ins), fns, run, int(fr)))
rows.sort(reverse=True)
for byts, n, fns, run, fr in rows[:3]:
    lines = byts / 16
    print(f"{run} f{fr}: {n} distinct instruction starts in {fns} functions, about {byts / 1024:.0f} KB of lifted SH-2 code touched = {lines:.0f} lines; cold fills "
          f"{lines * 7:.0f} cycles from HWRAM ({100 * lines * 7 / BUD:.0f}% of a frame), {lines * 56:.0f} from LWRAM ({100 * lines * 56 / BUD:.0f}%)")
