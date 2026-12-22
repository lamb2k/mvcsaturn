#!/usr/bin/env python3
"""lane romclass (98): how much of the plain (not ROM aware) data reads of a lift the 104 route MAME census ever executed.
usage: rc_cover.py LIFTDIR TRDIR OUT.json   (LIFTDIR = lift folder; TRDIR = matchcode tr folder: NAME/fetch.bin, one bit per 2 bytes of the 68000 code space, every opcode word fetched in the route)
A lifted instruction whose statement reads memory through the plain macros RD8/16/32 (not RDF, not the fast RDR of a6) is a plain read. If it ran in some route and the ROM census (rc_tap.lua) never saw it read ROM,
its reads were RAM on that route. If it ran in no route, nothing says what it reads: that is the residue a census cannot reach (list it, or close it by a rule).
Writes {"plain": [...], "plain_run": [...], "plain_unrun": [...], "fn_plain_unrun": {fn: n}} (addresses). Outputs stay outside git (game derived)."""
import collections
import json
import pathlib
import re
import sys

lift = pathlib.Path(sys.argv[1])
tr = pathlib.Path(sys.argv[2])
out = pathlib.Path(sys.argv[3])
P = re.compile(r"P\(0x([0-9a-f]+)u\);")
FN = re.compile(r"^void f_([0-9a-f]+)\(void\)")
PLAIN = re.compile(r"(?<![A-Za-z0-9_])RD(8|16|32)\(")
ran = bytearray(0x20000)
n = 0
for d in sorted(tr.iterdir()):
    f = d / "fetch.bin"
    if f.exists():
        b = f.read_bytes()
        for i in range(min(len(b), len(ran))):
            ran[i] |= b[i]
        n += 1


def executed(a):
    i = a >> 1
    return i < 0x100000 and (ran[i >> 3] >> (i & 7)) & 1


plain, run, unrun = set(), set(), set()
fnun = collections.Counter()
fn_of = {}
files = sorted(list(lift.glob("sh2/c*/lifted_*.c")) + list(lift.glob("ovl/g/c*/lifted_*.c")))
for f in files:
    cur = None
    for line in f.read_text(errors="replace").split("\n"):
        mf = FN.match(line)
        if mf:
            cur = int(mf[1], 16)
        ms = list(P.finditer(line))
        for k, m in enumerate(ms):
            a = int(m[1], 16)
            seg = line[m.end(): ms[k + 1].start() if k + 1 < len(ms) else len(line)]
            if PLAIN.search(seg):
                plain.add(a)
                fn_of.setdefault(a, cur)
for a in plain:
    (run if executed(a) else unrun).add(a)
for a in unrun:
    fnun[fn_of.get(a)] += 1
out.write_text(json.dumps({"routes": n, "plain": sorted(plain), "plain_run": sorted(run), "plain_unrun": sorted(unrun), "fn_plain_unrun": {str(k): v for k, v in fnun.items()}}))
print(n, "routes of fetch bitmaps;", len(plain), "plain read instructions;", len(run), "ran in some route;", len(unrun), "ran in none,", len(fnun), "functions")
