#!/usr/bin/env python3
"""lane matchcode: groups.json of tools/build/ovl.py -> the two strings the host overlay model reads (OVL_GINFO file, OVL_SLOTD env value).
usage: ovl_ginfo.py groups.json OUT_GINFO [--rgn KB,KB,..] [--win KB,KB,..]   (prints the OVL_SLOTD value)
Per group line: kind need type char (type 1 = a fighter's group, char = its code). Slot sizes in KB as in the build (the same lists build.py takes)."""
import json, sys
G = json.load(open(sys.argv[1]))["groups"]
open(sys.argv[2], "w").write("".join(f"{g.get('kind', 2)} {g.get('need', g['cls'] * 1024)} {1 if g.get('type') == 'char' else 0} {g.get('char') if g.get('char') is not None else -1}\n" for g in G))
args = sys.argv[3:]
rgn = win = []
for i, a in enumerate(args):
    if a == "--rgn": rgn = [int(x) for x in args[i + 1].split(",") if x]
    if a == "--win": win = [int(x) for x in args[i + 1].split(",") if x]
print(",".join([f"0:{k * 1024}" for k in rgn] + [f"1:{k * 1024}" for k in win]))
