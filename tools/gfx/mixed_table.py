#!/usr/bin/env python3
"""mixed lane: per character art pages for every tier of mixed_rules.json with the real MVT2 encoder (HOST). usage: mixed_table.py OUT.json [ci ...]  (default: the 15 selectable fighters)
Env as mixed_plan.py."""
import sys, json, time
import mixed_plan as P
NAMES = P.NAMES
if __name__ == "__main__":
    out = {}; cis = [int(x) for x in sys.argv[2:]] or sorted(NAMES)
    for ci in cis:
        t = time.time(); out[NAMES[ci]] = {}
        for tier, rule in P.RULES["tiers"].items():
            p = P.plan(ci, dict(rule)); s = P.size(p)
            out[NAMES[ci]][tier] = dict(pages=s["pages"], pages_f=round(s["pages_f"], 2), file_bytes=s["file_bytes"], btab=s["btab_bytes"], nidx=s["nidx"], full=s["stored_full"], shrunk=s["stored_shrunk"],
                                        blocks_shrunk=p["nshrunk_blocks"], frames_full=p["frames_full"], frames_shrunk=p["frames_shrunk"], extras=p["extras"])
        print(NAMES[ci], {k: round(v["pages_f"], 1) for k, v in out[NAMES[ci]].items()}, round(time.time() - t), "s", flush=True)
        json.dump(out, open(sys.argv[1], "w"), indent=1)
