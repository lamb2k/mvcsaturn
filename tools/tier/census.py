#!/usr/bin/env python3
"""lane codetier (RUNTIME 79): the function level code census of the host runner (HOST, tools/host/host_kernel.c env FNSEG and FNLIST).
  census.py fnlist HOSTDIR OUT          the lifted function addresses (HOSTDIR/c*/lifted_mem.c), one a line: FNLIST of the runner
  census.py fnmap  HOSTDIR OUT.pkl      {function: [instruction addresses]} of the lifted chunks
  census.py build  MAP.pkl SEGDIR F8DIR OUT.pkl   SEGDIR/NAME.fns (one runner replay of a golden each) joined with the fight lists F8DIR/NAME.f8 (stage and fighters of each fight)
Segment files hold, per phase (0 title, 1 select, 2 stage card and VS, 3 fight, 4 win, 5 continue, 6 game over, 7 other) and fight number, the executed instruction addresses
as runs of 2-byte words, and per function the entry counts per phase. A function counts as entered in a segment when its entry instruction ran.
Output pickle: {"fights": [{route, k, stage, chars, fn (set), sel, vs, win, cont}], "routes": {route: {phase: set}}, "cnt": {route: {func: [8 counts]}}}.
Everything here is derived from the game: keep the outputs outside git."""
import sys, re, glob, os, pickle, struct, collections


def fnlist(host, out):
    s = set()
    for c in glob.glob(host + "/c*/lifted_mem.c"):
        for line in open(c, errors="replace"):
            m = re.match(r"^(?:__attribute__\(\(weak\)\) )?void f_([0-9a-f]+)\(void\)\{", line)
            if m: s.add(int(m[1], 16))
    open(out, "w").write("\n".join("%x" % f for f in sorted(s)) + "\n")
    print(len(s), "functions")


def fnmap(host, out):
    M = {}; cur = None
    for c in sorted(glob.glob(host + "/c*/lifted_mem.c")):
        for line in open(c, errors="replace"):
            m = re.match(r"^(?:__attribute__\(\(weak\)\) )?void f_([0-9a-f]+)\(void\)\{", line)
            if m: cur = int(m[1], 16); M.setdefault(cur, set()); continue
            if cur is None: continue
            for a in re.findall(r"P\(0x([0-9a-f]+)u\)", line): M[cur].add(int(a, 16))
    pickle.dump({k: sorted(v) for k, v in M.items()}, open(out, "wb"))
    print(len(M), "functions")


def read(path, M):
    b = open(path, "rb").read()
    if b[:4] != b"FNS1": raise ValueError("not a FNSEG file")
    n, = struct.unpack_from("<I", b, 4); p = 8; segs = {}
    for _ in range(n):
        ph, fi, irq, nr = struct.unpack_from("<4I", b, p); p += 16
        runs = struct.unpack_from("<%dI" % (2 * nr), b, p); p += 8 * nr
        bits = set()
        for i in range(nr):
            for w in range(runs[2 * i], runs[2 * i] + runs[2 * i + 1]): bits.add(w * 2)
        segs[(ph, fi)] = (irq, {f for f in M if f in bits})
    nf, = struct.unpack_from("<I", b, p); p += 4; cnt = {}
    for _ in range(nf):
        a, *c = struct.unpack_from("<9I", b, p); p += 36; cnt[a] = c
    return segs, cnt


def f8info(f8dir, name):
    p = f8dir + "/" + name + ".f8"
    if not os.path.exists(p): return None
    out = {}
    for l in open(p):
        if l.startswith("fight"):
            w = l.split(); out[int(w[1])] = (int(w[3]), tuple(int(x) for x in w[5:9]))
    return out


def build(mp, segdir, f8dir, out):
    M = pickle.load(open(mp, "rb")); fights = []; routes = {}; cnts = {}
    for p in sorted(glob.glob(segdir + "/*.fns")):
        name = os.path.basename(p)[:-4]
        try: segs, c = read(p, M)
        except Exception as e: print("bad", name, e); continue
        if not segs: continue
        info = f8info(f8dir, name); R = collections.defaultdict(set)
        for (ph, fi), (irq, fs) in segs.items(): R[ph] |= fs
        routes[name] = dict(R); cnts[name] = c
        for (ph, fi), (irq, fs) in sorted(segs.items()):
            if ph != 3: continue
            inf = info.get(fi - 1) if info else None
            fights.append(dict(route=name, k=fi, stage=inf[0] if inf else -1, chars=inf[1] if inf else (), fn=fs,
                               sel=segs.get((1, fi - 1), (0, set()))[1], vs=segs.get((2, fi - 1), (0, set()))[1],
                               win=segs.get((4, fi), (0, set()))[1], cont=segs.get((5, fi), (0, set()))[1]))
    pickle.dump(dict(fights=fights, routes=routes, cnt=cnts), open(out, "wb"))
    print(len(routes), "routes", len(fights), "fights", sum(1 for f in fights if f["stage"] < 0), "without fight list info")


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "fnlist": fnlist(sys.argv[2], sys.argv[3])
    elif c == "fnmap": fnmap(sys.argv[2], sys.argv[3])
    elif c == "build": build(*sys.argv[2:6])
    else: sys.exit(__doc__)
