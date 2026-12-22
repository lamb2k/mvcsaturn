#!/usr/bin/env python3
"""lane screens (2026-11-17): the screen-only art sets from the MAME tile census (common_cap.lua / scr_cap.lua, per game mode, picks and stage).
Fight sets are built as artfit_common.py does but from mode 8 only (CF0 fight common, CSnn stage art); the later screens are separate files loaded when their screen is up:
  WQnn  win quote of winner character index nn (mode 12): drawn tiles in no fighter file of the four picks, not in CF0, not in the stage file
  CE    continue and game over (modes 16, 20)
  CA    score table and attract pages after game over (mode 24)
The winner of a run is read from the run's name (cap dir NAME_<variant>: A P1 first wins, B P2 first, C P1 second, D P2 second; picks in the mode key are P1 first, P1 second, P2 first, P2 second).
usage: scr_sets.py CENSUS_DIR CAP_DIR OUT_DIR       env as artfit_mx.py (AW_*). Derived game data, output stays outside git."""
import os, sys, glob, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, art75_lib as L
from artfit_common import files_of, load

def main(cdir, capdir, out):
    os.makedirs(out, exist_ok=True)
    E = L.setup(); tiles = E["tiles"]; ntile = len(tiles)
    per = load(cdir)                                  # (route, key) -> tile -> frames, the 25 routes of artfit
    caps = {}
    for fn in sorted(glob.glob(os.path.join(capdir, "*", "tiles.txt"))):
        run = os.path.basename(os.path.dirname(fn)); d = collections.defaultdict(dict)
        for l in open(fn):
            k, t, n = l.split(); d[k][int(t, 16)] = int(n)
        caps[run] = d
    # fight common from mode 8 keys of the 25 routes and the capture runs
    st = collections.defaultdict(set); cf = set(); cache = {}
    def fset(picks):
        if picks not in cache:
            s = set()
            for pid in picks: s |= files_of(E, pid)
            cache[picks] = s
        return cache[picks]
    allm8 = []
    for (route, k), tt in list(per.items()):
        if k.startswith("8|"): allm8.append((k, tt))
    for run, d in caps.items():
        for k, tt in d.items():
            if k.startswith("8|"): allm8.append((k, tt))
    for k, tt in allm8:
        _, picks, stage = k.split("|"); picks = tuple(int(x) for x in picks.split(","))
        for t in tt:
            if t < ntile and t not in fset(picks): st[t].add(int(stage))
    cs = collections.defaultdict(set); cf0 = set()
    for t, v in st.items():
        if len(v) == 1: cs[next(iter(v))].add(t)
        else: cf0.add(t)
    sets = collections.defaultdict(set); wq_by_run = {}
    for run, d in caps.items():
        if not run.startswith("w_"): continue                      # runs of other kinds (stage poke census) only add fight tiles
        var = run.rsplit("_", 1)[1]
        for k, tt in d.items():
            p = k.split("|")
            if p[0] not in ("12", "16", "20", "24"): continue
            picks = tuple(int(x) for x in p[1].split(",")); stage = int(p[2])
            need = {t for t in tt if t < ntile and t not in fset(picks) and t not in cf0 and t not in cs.get(stage, ())}
            if p[0] == "12":
                slot = dict(A=0, B=2, C=1, D=3)[var]; w = picks[slot]
                sets["WQ%02x" % w] |= need; wq_by_run.setdefault((run, w), set()).update(need)
            elif p[0] in ("16", "20"): sets["CE"] |= need
            else: sets["CA"] |= need
    summ = {}
    for g, s in sorted(sets.items()):
        open(os.path.join(out, g + ".txt"), "w").write("".join("%x\n" % t for t in sorted(s)))
        summ[g] = len(s)
    json.dump(dict(cf0=len(cf0), stages={k: len(v) for k, v in cs.items()}, sets=summ), open(os.path.join(out, "summary.json"), "w"), indent=1)
    open(os.path.join(out, "cf0.txt"), "w").write("".join("%x\n" % t for t in sorted(cf0)))
    for s, v in cs.items(): open(os.path.join(out, "CS%02d.txt" % s), "w").write("".join("%x\n" % t for t in sorted(v)))
    # same winner across runs: how much differs
    by_w = collections.defaultdict(list)
    for (run, w), s in wq_by_run.items(): by_w[w].append((run, len(s), s))
    rep = {}
    for w, lst in sorted(by_w.items()):
        u = set().union(*[x[2] for x in lst]); i = set.intersection(*[x[2] for x in lst])
        rep["%02x" % w] = dict(runs=len(lst), union=len(u), inter=len(i), sizes=[x[1] for x in lst][:8])
    json.dump(rep, open(os.path.join(out, "winner_runs.json"), "w"), indent=1)
    print(json.dumps(dict(cf0=len(cf0), sets=summ), indent=1)); print(json.dumps(rep))

if __name__ == "__main__":
    main(*sys.argv[1:4])
