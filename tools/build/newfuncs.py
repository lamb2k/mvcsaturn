#!/usr/bin/env python3
"""Lane liftgap (RUNTIME 77): put the functions of a new code map that no list holds into the group (or the resident list) of the nearest lower listed function.
A restored jump table entry makes the lifter cut a new function out of a body (a table target outside the body is a tail call), and build.py refuses a function that no list holds.
usage: newfuncs.py CODEDIR LISTDIR     CODEDIR: cfg_dyn.json and split_dyn_n.json of the new map; LISTDIR: spec_q7.json, groups_q7.json, res_q7.txt, sizeU.json (the recipe's lists)
Writes LISTDIR/{spec_q7.json,groups_q7.json,res_q7.txt,sizeU.json}.new and LISTDIR/newfuncs.json (function -> group); build.py takes them with the same names minus .new (tools/pages/nbl.sh RESNEW=1).
All inputs are game derived and stay outside git."""
import bisect
import json
import pathlib
import sys

code, lists = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
NATIVE = set(json.load(open(pathlib.Path(__file__).with_name("native.json"))))  # addresses in the game; not published
spec = json.load(open(lists / "spec_q7.json"))
host = json.load(open(lists / "groups_q7.json"))
res = [int(x, 16) for x in open(lists / "res_q7.txt").read().split()]
where = {int(f, 16): g["name"] for g in spec["groups"] for f in g["funcs"]}
where.update({f: "RES" for f in res})
cfg, split = json.load(open(code / "cfg_dyn.json")), json.load(open(code / "split_dyn_n.json"))
new = sorted((set(cfg["funcs"]) | set(split)) - NATIVE - set(where))
old = sorted(where)
asg, near = {}, {}
for f in new:
    nb = old[bisect.bisect_left(old, f) - 1]
    near[f] = nb
    asg[f] = where[nb] if nb in where else asg[nb]
    print(f"new function {f:x} -> {asg[f]} (nearest lower listed {nb:x})")
by = {g["name"]: g for g in spec["groups"]}
for f in new:
    if asg[f] == "RES":
        res.append(f)
    else:
        by[asg[f]]["funcs"].append(f"{f:x}")
        for g in host["groups"]:                       # the host overlay model's group list holds the same function as an integer
            if near[f] in g["funcs"]:
                g["funcs"].append(f)
                break
sizes = json.load(open(lists / "sizeU.json"))
for f in new:
    sizes.setdefault(f"{f:x}", [256, 256])             # a stand-in size: it only decides where a group that is too big is cut
json.dump(spec, open(lists / "spec_q7.json.new", "w"))
json.dump(host, open(lists / "groups_q7.json.new", "w"))
open(lists / "res_q7.txt.new", "w").write(" ".join(f"{x:x}" for x in sorted(res)))
json.dump(sizes, open(lists / "sizeU.json.new", "w"))
json.dump({f"{k:x}": v for k, v in asg.items()}, open(lists / "newfuncs.json", "w"))
print(len(new), "new functions")
