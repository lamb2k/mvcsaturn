#!/usr/bin/env python3
"""lane pages (RUNTIME 68): the coverage campaign plan. Prints one job line per script: NAME PICK1 PICK2 STYLE SEED. Versus scripts (both sides driven by the pad bot, tools/routes/bot.lua), four different fighters a script,
a balanced design: every fighter appears about the same number of times, as lead and as partner, on both sides, against changing opponents.
usage: cov_plan.py N [FIRST_INDEX]"""
import sys, random
n = int(sys.argv[1]); first = int(sys.argv[2]) if len(sys.argv) > 2 else 1
cells = ["0,0", "0,1", "0,2", "1,2", "1,1", "1,0", "2,0", "2,1", "2,2", "3,2", "3,1", "3,0", "4,0", "4,1", "4,2"]
rnd = random.Random(20261118 + first)
deck = []
for i in range(first, first + n):
    if len(deck) < 4: deck += rnd.sample(range(15), 15)
    pick = []
    while len(pick) < 4:
        c = deck.pop(0)
        if c in pick: deck.append(c); continue
        pick.append(c)
    print("c%03d %s;%s %s;%s %s %d" % (i, cells[pick[0]], cells[pick[1]], cells[pick[2]], cells[pick[3]], "super" if i % 2 else "mix", 100 + i))
