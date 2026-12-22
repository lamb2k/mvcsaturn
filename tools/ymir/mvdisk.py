#!/usr/bin/env python3
"""mvdisk.py: the disc side of a Ymir run (lane diskahead, RUNTIME 81; MODELLED-YMIR, a lower bound for a console).
  row RUN...                 one line a run: ticks, PIC, stalls, the fight window disc counters (sat_dacc: waits and spins by kind, ROMD.BIN / OVL.BIN / ROMG.BIN read calls and sectors), fills, sat_dk
  fills RUN                  the miss timeline of an image built with -DSAT_FLOG: every granule fill (sector, half, vblank gap, sector distance to the one before), piece load (2) and code group (3) of the fight window
  groups OVLBIN RUN...       code group loads of the window: sectors, how many were loaded within 12 vblanks of the one before, and file adjacent to it
  sim RUN...                 replay the fill demand of an old policy run (-DSAT_FLOG, sat_dk_sec = 0) against ring policies: accesses of one sector a fill with the other half kept while the ring has free slots
Cost model fitted on the slave's own service times of 5 runs (sat_svc): an access = 1.62 frames + 0.39 frame a sector (CD 2x, Ymir's CD block seeks a fixed 5 drive ticks a Play).
usage: python -I tools/ymir/mvdisk.py row RUN... | fills RUN | groups OVL.BIN RUN... | sim RUN..."""
import sys, os, re, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mvstall, mvnw
FIX, SEC = 1.62, 0.39


def words(run, name):
    t = open(run + "/run.log", errors="ignore").read()
    m = re.findall(r"\d " + name + r" \[([\d, ]+)\]", t)
    return [int(x) for x in m[-1].split(",")] if m else None


def row(run):
    run = run.rstrip("/"); r = mvnw.row(run)
    d = words(run, "sat_dacc") or [0] * 16; gr = words(run, "sat_gran") or [0] * 16; dk = words(run, "sat_dk") or [0] * 8
    print("%-14s gS %s gW %s pW %s | stalls %s lost %s | waits fill %d grp %d, spins %d / %d | ROMD acc %d sec %d, OVL acc %d sec %d, ROMG acc %d sec %d | fills(all) %d | sat_dk %s" % (
        os.path.basename(run), r.get("gS"), r.get("gW"), r.get("pW"), r.get("stalls"), r.get("lost"), d[1], d[2], d[6], d[7], d[10], d[11], d[12], d[13], d[14], d[15], gr[12], dk[:5]))


def flog(run):
    run = run.rstrip("/"); fl = mvstall.dump(run, "sat_flog"); n = mvstall.dump(run, "sat_flog_n")[0]
    return [(fl[2 * i] >> 4, fl[2 * i] & 15, fl[2 * i + 1]) for i in range(min(n, 384))]


def fills(run):
    last_vb = 0; last = None
    for vb, kind, v in flog(run):
        if kind == 1:
            s = v >> 4
            print("%6d fill sector %5d (piece %4d +%d) half %d  dvb %4d  dsec %s" % (vb, s, s // 3, s % 3, v & 1, vb - last_vb, "" if last is None else s - last)); last = s
        elif kind == 2: print("%6d piece load, address 0x%06x (page offset 0x%03x)  dvb %4d" % (vb, v, v & 0xfff, vb - last_vb))
        else: print("%6d group %4d  dvb %4d" % (vb, v, vb - last_vb))
        last_vb = vb
    F = [(vb, v >> 4, v & 1) for vb, k, v in flog(run) if k == 1]
    print("fills %d, distinct (sector, half) %d, distinct sectors %d, back to back in one sector %d" % (len(F), len({(s, h) for _, s, h in F}), len({s for _, s, h in F}), sum(1 for a, b in zip(F, F[1:]) if a[1] == b[1] and b[0] - a[0] <= 1)))


def groups(ovl, runs):
    d = open(ovl, "rb").read(4096); n = struct.unpack(">I", d[4:8])[0]
    ent = [struct.unpack(">II", d[8 + 8 * i:16 + 8 * i]) for i in range(n)]; secs = [(nb + 2047) // 2048 for o, nb in ent]
    for run in runs:
        G = [(vb, v) for vb, k, v in flog(run) if k == 3]; near = adj = 0
        for a, b in zip(G, G[1:]):
            if b[0] - a[0] <= 12:
                near += 1; adj += ent[b[1]][0] == ent[a[1]][0] + secs[a[1]]
        print("%s groups %d sectors %d next within 12 vblanks %d, file adjacent %d ids %s" % (os.path.basename(run.rstrip("/")), len(G), sum(secs[g] for _, g in G), near, adj, [g for _, g in G][:40]))


def sim(runs):
    def demand(run):
        o = []
        for vb, k, v in flog(run):
            if k == 1:
                s = v >> 4; p, q = divmod(s, 3); e = (2 * p + q, v & 1)
                if not o or o[-1] != e: o.append(e)
        return o
    def go(D, spec, N=120):
        ring = collections.deque(); res = set(); acc = ev = 0
        for ds, h in D:
            if (ds, h) in res: continue
            acc += 1; want = [(ds, h)] + ([(ds, 1 - h)] if spec and len(ring) + 2 <= N and (ds, 1 - h) not in res else [])
            for e in want:
                if len(ring) >= N: res.discard(ring.popleft()); ev += 1
                ring.append(e); res.add(e)
        return acc, ev
    for run in runs:
        D = demand(run); a0, e0 = go(D, False); a1, e1 = go(D, True)
        print("%s demand %d: one run a fill %d accesses (%d evictions) %.1f frames; sector with free-first sibling %d (%d) %.1f frames" % (os.path.basename(run.rstrip("/")), len(D), a0, e0, (FIX + SEC) * a0, a1, e1, (FIX + SEC * 2) * a1 if False else FIX * a1 + SEC * a1))


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "row": [row(r) for r in sys.argv[2:]]
    elif c == "fills": fills(sys.argv[2])
    elif c == "groups": groups(sys.argv[2], sys.argv[3:])
    elif c == "sim": sim(sys.argv[2:])
    else: print(__doc__)
