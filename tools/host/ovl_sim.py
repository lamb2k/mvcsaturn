#!/usr/bin/env python3
"""lane fit3: replay of an overlay call trace (host_kernel.c OVL_TRACE) through the overlay policy of the host model (host_kernel.c ov_pick / ov_load / ov_tick, which mirror rt.c) with any grouping.
The trace holds what the game did (calls and returns of overlay functions per context, task drops, the mode and the four picks), which does not depend on the slot policy, so a new grouping (functions pinned
resident, functions moved between groups, other slot sizes) is tried in seconds instead of a 127,000 IRQ host run.  Sanity: with the grouping the trace was made with, the loads equal the host run's OVLSTAT.
usage: ovl_sim.py TRACE GROUPS_JSON SLOTD [--remap FILE] [--ginfo FILE] [--no-preload] [--out LOG]
  GROUPS_JSON: groups.json of tools/build/ovl.py (functions -> group index, kind/need/type/char per group), or with --ginfo the ginfo file of the new grouping
  SLOTD: "kind:bytes,..." as OVL_SLOTD;  --remap: lines "hexaddr group" (group -1 = resident), as OVL_REMAP."""
import sys, json, struct, collections
import array

class OvlFatal(RuntimeError):
    def __init__(self, g, msg): super().__init__(msg); self.g = g

def load_groups(path):
    G = json.load(open(path))["groups"]
    gi = [(g.get("kind", 2), g.get("need", g["cls"] * 1024), 1 if g.get("type") == "char" else 0, g["char"] if g.get("char") is not None else -1) for g in G]
    return gi

def read_ginfo(path):
    out = []
    for l in open(path):
        k, n, t, c = l.split()
        out.append((int(k), int(n), int(t), int(c)))
    return out

def sim(trace, gi, slotd, remap=None, preload=True, evict_preload=False, log=None, nticks=None, tasks=16):
    ns = len(slotd)
    skind = [k for k, b in slotd]; ssz = [b for k, b in slotd]
    res = [-1] * ns; used = [0] * ns
    act = [[0] * ns for _ in range(tasks + 2)]
    stk = [[] for _ in range(tasks + 2)]
    clock = 0
    loads = pre = dem = fight = evicts = calls = 0
    perg = collections.Counter(); cause = collections.Counter(); phase = collections.Counter()
    pk = [0, 0, 0, 0]; stable = 0; mode = 0; card = 0
    ginf = gi
    def picked(g):
        if not preload or g < 0 or g >= len(ginf) or ginf[g][2] != 1: return 0
        return 1 if ginf[g][3] in pk else 0
    def pick(g):
        need = ginf[g][1]; k = ginf[g][0]
        v = -1; bt = None; fsz = 0xffffffff
        for s in range(ns):
            if ssz[s] < need or (k != 2 and skind[s] != k): continue
            if res[s] < 0:
                if ssz[s] < fsz: fsz = ssz[s]; v = s
            elif fsz == 0xffffffff:
                if sum(a[s] for a in act) == 0:
                    pks = picked(res[s]); key = used[s] + (0x40000000 if pks else 0)
                    if v < 0 or res[v] < 0 or pks < picked(res[v]) or (pks == picked(res[v]) and key < bt):
                        bt = key; v = s
        return v
    def load(g, pr, md, v_):
        nonlocal clock, loads, pre, dem, fight, evicts
        v = pick(g)
        if v < 0: raise OvlFatal(g, f"OVLFATAL no slot for group {g} need {ginf[g][1]} at IRQ {v_}")
        if log is not None: log.append((v_, md, g, v, res[v], 'p' if pr else 'd'))
        if res[v] >= 0: evicts += 1
        res[v] = g; loads += 1
        if pr: pre += 1
        else:
            dem += 1
            if md == 8: fight += 1
            phase[(v_ // 10000)] += 1
        clock += 1; used[v] = clock
        perg[g] += 1
        return v
    def tick(v_):
        nonlocal stable, clock
        if not preload: return
        if not (mode >= 8 or (mode == 4 and (card != 0 or stable >= 180))): return
        if pk[0] >= 0x40 and pk[1] >= 0x40: return
        while True:
            bg = -1; bn = 0
            for j in range(4):
                i = pk[j]
                if i < 2 or i >= 64 or (i & 1): continue
                for g in range(len(ginf)):
                    if ginf[g][2] == 1 and ginf[g][3] == i:
                        s = res.index(g) if g in res else -1
                        if s >= 0:
                            clock += 1; used[s] = clock; continue
                        if ginf[g][1] > bn: bn = ginf[g][1]; bg = g
            if bg < 0: break
            pv = pick(bg)
            if pv < 0: break
            if res[pv] >= 0:
                if not evict_preload: break
                break
            load(bg, 1, mode, v_)
    W = trace
    last_tick = 0
    n = len(W) // 4
    w0 = W[0::4]
    kl = [x & 0xff for x in w0]; cl = [(x >> 8) & 0xff for x in w0]; ml = [(x >> 16) & 0xff for x in w0]; gl = W[1::4]; fl = W[2::4]; vl = W[3::4]
    ticks_done = 0
    def do_ticks_upto(v_, first_state):
        nonlocal last_tick, stable, mode, card, pk
        # ticks last_tick+1 .. v_-1 with the current state, then tick v_ (after applying a state event that opens the IRQ)
        for t in range(last_tick + 1, v_ + 1):
            if t == v_ and first_state is not None:
                st, st2 = first_state
                mode = st & 0xff; card = (st >> 8) & 0xff
                npk = [(st >> 16) & 0xff, (st >> 24) & 0xff, st2 & 0xff, (st2 >> 8) & 0xff]
                # note: RAMB[0x40b1+2j] : record has j=0,1 in st, 2 and 3 in st2
                same = npk == pk
                pk = npk
                stable = stable + 1 if same else 0
            else:
                stable += 1   # picks unchanged
            tick(t)
        last_tick = v_
    for i in range(n):
        k = kl[i]; v_ = vl[i]
        if v_ > last_tick or (k == 4 and v_ == last_tick):
            fs = None
            if k == 4: fs = (gl[i], fl[i])
            if v_ > last_tick: do_ticks_upto(v_, fs)
            if k == 4: continue
        if k == 4: continue
        c = cl[i]
        if k == 1:
            g = gl[i]; fa = fl[i]
            if remap is not None:
                g = remap.get(fa, g)
            if g < 0:
                stk[c].append((-1, -1)); continue
            calls += 1
            s = res.index(g) if g in res else -1
            if s < 0: s = load(g, 0, ml[i], v_); cause[fa] += 1
            clock += 1; used[s] = clock
            act[c][s] += 1; stk[c].append((g, s))
        elif k == 2:
            if stk[c]:
                g, s = stk[c].pop()
                if g >= 0 and act[c][s]:
                    act[c][s] -= 1
        elif k == 3:
            t = gl[i]
            if 0 <= t < tasks:
                act[t] = [0] * ns; stk[t] = []
    return dict(calls=calls, loads=loads, pre=pre, dem=dem, fight=fight, evicts=evicts, perg=perg, cause=cause, phase=phase, last=last_tick)

def read_trace(p):
    a = array.array('I'); a.frombytes(open(p, 'rb').read()); return a

if __name__ == "__main__":
    a = sys.argv[1:]
    tr = read_trace(a[0]); gi = load_groups(a[1])
    slotd = [tuple(int(x) for x in t.split(":")) for t in a[2].split(",")]
    r = sim(tr, gi, slotd)
    print({k: v for k, v in r.items() if k not in ("perg", "phase")})
