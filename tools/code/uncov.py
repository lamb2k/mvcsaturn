#!/usr/bin/env python3
"""Lane liftgap (RUNTIME 77): executed 68000 words (tools/code/mc_tap.lua fetch.bin bitmaps, one MAME replay of a route each) that a code map (cfg_dyn.json) does not cover.
A word read as data through the opcode space (pc-relative tables and constants) is fetched too, so the baseline routes' own uncovered words (clean on the host) are taken out first.
  uncov.py CFG --base BASE.set FETCH.bin...      make the baseline set from routes the host runs clean
  uncov.py CFG BASE.set OUT.txt FETCH.bin...     runs of new uncovered words (first last fetches, hex) to OUT.txt, printed
  uncov.py --like OUT.txt                        which of those runs decode as instructions that end exactly at the last fetched word (the others are data)
A bra slot table entry is 4 bytes and the map counts 2 per entry, so the second word of a slot shows up as a one word run: not code. The host runner's verdict (BADJUMP, an
unlifted target) is the proof; this only says where to look. Needs MVC_DUMPS for --like (ops.bin)."""
import json
import os
import pickle
import sys


def load(cfgf):
    cfg = json.load(open(cfgf))
    cov = set()
    for k, n in cfg["seen"].items():
        a = int(k, 16)
        cov.update(range(a, a + n, 2))
    for k, v in cfg["tables"].items():
        a = int(k, 16)
        cov.update(range(a, a + 2 * len(v) + 2, 2))
    return cov


def fetched(files, cov):
    fe = {}
    for f in files:
        b = open(f, "rb").read()
        for i, v in enumerate(b):
            if v:
                for k in range(8):
                    if v >> k & 1:
                        a = (i * 8 + k) * 2
                        if a < 0x100000 and a not in cov:
                            fe[a] = fe.get(a, 0) + 1
    return fe


def like(path):
    import capstone
    ops = open(os.path.join(os.environ["MVC_DUMPS"], "ops.bin"), "rb").read()
    md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_000 | capstone.CS_MODE_BIG_ENDIAN)
    for line in open(path):
        w = line.split()
        a, b, n = int(w[0], 16), int(w[1], 16), int(w[2])
        p, ok, cnt, last = a, True, 0, ""
        while p <= b:
            ins = None
            for x in md.disasm(ops[p:p + 12], p, 1):
                ins = x
            if ins is None:
                ok = False
                break
            cnt += 1
            last = ins.mnemonic + " " + ins.op_str
            p += ins.size
        print("%x-%x words %d fetches %d decode=%s exact=%s ninstr=%d last=%s" % (a, b, (b - a) // 2 + 1, n, ok, ok and p == b + 2, cnt, last))


if sys.argv[1] == "--like":
    like(sys.argv[2])
elif sys.argv[2] == "--base":
    cov = load(sys.argv[1])
    fe = fetched(sys.argv[4:], cov)
    pickle.dump(set(fe), open(sys.argv[3], "wb"))
    print("baseline uncovered words", len(fe))
else:
    cov = load(sys.argv[1])
    base = pickle.load(open(sys.argv[2], "rb"))
    fe = {a: n for a, n in fetched(sys.argv[4:], cov).items() if a not in base}
    runs = []
    for a in sorted(fe):
        if runs and a - runs[-1][1] <= 6:
            runs[-1][1] = a
        else:
            runs.append([a, a])
    open(sys.argv[3], "w").write("".join("%x %x %d\n" % (a, b, sum(fe.get(x, 0) for x in range(a, b + 2, 2))) for a, b in runs))
    print(len(fe), "new uncovered executed words in", len(runs), "runs")
    for a, b in runs[:80]:
        print(hex(a), hex(b), sum(fe.get(x, 0) for x in range(a, b + 2, 2)))
