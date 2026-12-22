#!/usr/bin/env python3
"""Neighbour expansion for the discovery loop: print the recovered functions (cfg_dyn.json funcs) within WINDOW bytes of any function in MISS files that are not in LIST.
The soft misses of one Saturn run come in clusters (a character's move code, one attract demo), so the next image takes the neighbours too.
usage: expand_neighbours.py WINDOW LIST MISS_FILE... > added.txt     env: MVC_CODE_OUT (cfg_dyn.json)"""
import bisect, json, os, sys

w = int(sys.argv[1], 0)
cur = {int(x, 16) for x in open(sys.argv[2]).read().split()}
miss = set()
for f in sys.argv[3:]:
    miss |= {int(x, 16) for x in open(f).read().split()}
c = json.load(open(os.path.join(os.environ["MVC_CODE_OUT"], "cfg_dyn.json")))
funcs = sorted({int(x) if not isinstance(x, str) else int(x, 16) for x in c["funcs"]})
add = set()
for m in miss:
    i = bisect.bisect_left(funcs, m - w)
    while i < len(funcs) and funcs[i] <= m + w:
        if funcs[i] not in cur:
            add.add(funcs[i])
        i += 1
print(" ".join(f"{x:x}" for x in sorted(add)))
sys.stderr.write(f"{len(miss)} misses -> {len(add)} neighbours within {w:#x}\n")
