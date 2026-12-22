#!/usr/bin/env python3
"""Lane liftgap (RUNTIME 77): cross-group tail-call loops in a set of lists. A tail jump into an overlay thunk runs the callee's group load at the caller's depth (mvc_ovl_call tail trampoline,
RUNTIME 76.10); two routines in different groups that tail call each other still thrash their slots (the 1P fatal 0xea was 0x5386e in group 9 and 0x53876 in group 174). This reads the lifted host
C (MVC_CODE_OUT/host/c*/lifted_mem.c, the tail calls are `f_X();return;`) and the lists (spec json and resident list), finds the strongly connected parts of the tail call graph that span more than one
group and prints them (size, groups, the functions); exit 1 when any exists. usage: tailloops.py HOSTDIR SPEC.json RES.txt [--only HEX,HEX...: report only loops with these functions]"""
import glob
import json
import re
import sys

host, spec, res = sys.argv[1], sys.argv[2], sys.argv[3]
only = {int(x, 16) for x in sys.argv[sys.argv.index("--only") + 1].split(",")} if "--only" in sys.argv else None
grp = {}
for g in json.load(open(spec))["groups"]:
    for f in g["funcs"]:
        grp[int(f, 16)] = g["name"].split(".")[0]
for f in open(res).read().split():
    grp[int(f, 16)] = "RES"
edge = {}
for fn in glob.glob(host + "/c*/lifted_mem.c"):
    s = open(fn, errors="replace").read()
    for p in re.split(r"\n(?=(?:static )?void f_[0-9a-f]+\()", s):
        m = re.match(r"(?:static )?void f_([0-9a-f]+)\(", p)
        if m:
            a = int(m.group(1), 16)
            edge[a] = {int(x, 16) for x in re.findall(r"\bf_([0-9a-f]+)\(\);\s*return;", p)} - {a}
sys.setrecursionlimit(100000)
idx, low, on, st, comp, n = {}, {}, set(), [], [], [0]


def sc(v):
    idx[v] = low[v] = n[0]; n[0] += 1; st.append(v); on.add(v)
    for w in edge.get(v, ()):
        if w not in edge:
            continue
        if w not in idx:
            sc(w); low[v] = min(low[v], low[w])
        elif w in on:
            low[v] = min(low[v], idx[w])
    if low[v] == idx[v]:
        c = []
        while True:
            w = st.pop(); on.discard(w); c.append(w)
            if w == v:
                break
        if len(c) > 1:
            comp.append(sorted(c))


for v in sorted(edge):
    if v not in idx:
        sc(v)
bad = 0
for c in comp:
    gs = sorted({grp.get(f, "?") for f in c})
    if len(gs) > 1 and (only is None or only & set(c)):
        bad += 1
        print("cross-group tail call loop, %d functions, groups %s: %s" % (len(c), gs, " ".join("%x:%s" % (f, grp.get(f, "?")) for f in c)))
print("%d tail call loops spanning groups (of %d loops, %d functions)" % (bad, len(comp), len(edge)))
sys.exit(1 if bad else 0)
