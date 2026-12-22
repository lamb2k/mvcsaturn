#!/usr/bin/env python3
"""Character -> sound-command sets from attributed match runs (audio3 lane). Input: run dirs made by corpus.lua (callers.txt: per queued message
the calling object's character code) . Output JSON (work folder, not git).
A message is (class, id); sides are folded (class c and c+4 have identical Z80 tables), so the key is "slot:id" with slot = (class-1)%4+1 for
classes 1..8, class 0 and 0xff kept as 0 / 255. Attribution: character code of the calling object (or the object that owns a projectile or effect);
messages with no character are 'system'. Character codes are the game's (id*2): see NAMES.
usage: charmap.py OUT.json RUN_DIR [RUN_DIR...]
Tier: MAME (68000 write tap)."""
import sys, os, json, collections

NAMES = {2: "War-Machine", 4: "Captain-America", 6: "Hulk", 8: "Wolverine", 10: "Gambit", 12: "Venom", 14: "Spider-Man", 18: "Ryu",
         20: "Captain-Commando", 22: "Chun-Li", 24: "Jin", 26: "Zangief", 28: "Strider", 30: "Morrigan", 32: "Mega-Man"}

def slot_key(d1):
    c, i = (d1 >> 8) & 0xff, d1 & 0xff
    if 1 <= c <= 8: c = (c - 1) % 4 + 1
    return c, i

def load_run(d):
    """-> dict(events=[(frame, slotclass, id, char, side)], roster=[codes], rosters=[[4 codes]...])"""
    ev = []; ros = []
    for l in open(os.path.join(d, "callers.txt")):
        a = l.split()
        if a[0] == "T":
            ros.append([int(x) for x in a[2:6]])
        elif a[0] == "E":
            f, d1, d2, a6, side, ch, own, och = int(a[1]), int(a[2], 16), int(a[3], 16), a[4], int(a[5]), int(a[6]), a[7], int(a[8])
            c, i = slot_key(d1)
            if c == 255: continue
            who = ch if ch else och
            ev.append((f, c, i, who, 2 if 5 <= ((d1 >> 8) & 0xff) <= 8 else 1))
    return dict(events=ev, rosters=ros)

if __name__ == "__main__":
    out = sys.argv[1]; runs = {}
    for d in sys.argv[2:]:
        runs[os.path.basename(d)] = load_run(d)
    json.dump(runs, open(out, "w"))
    chars = collections.Counter()
    for r in runs.values():
        for e in r["events"]: chars[e[3]] += 1
    print(len(runs), "runs; attributed events per character code:", dict(sorted(chars.items())))
