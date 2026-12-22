#!/usr/bin/env python3
"""Decode the select-screen cursor codes from the program dump and print BOT_PICK strings that unlock each hidden character.

usage: mkhidden.py PROG.bin [CODE]      PROG.bin is the data-view dump (outside git). Prints derived text only.
How the game does it (MAME, static): the routine at 0xc7d2 follows the cursor's hover id; a table of ids (one per code,
terminated by 0xffff, tables at 0xc82a, 0xc84c, 0xc884, 0xc8c6, 0xc912, 0xc960) must be visited in order, one id per cursor
move. On a match one bit of the cursor's flag byte is set and the cursor neighbour table switches from 0xe1a44 to a
per-code table (0xe1afc + 0xb8 * code); that table gives one cell a neighbour link to a hidden id. A non-zero byte at
0xc8 in the program sets all codes at once (it is 0 in this ROM)."""
import struct, sys
GRID = {0x16: (0, 0), 0x12: (0, 1), 0x1a: (0, 2), 0x1e: (1, 0), 0x14: (1, 1), 0x20: (1, 2), 0x1c: (2, 0), 0x0e: (2, 1),
        0x18: (2, 2), 0x04: (3, 0), 0x0c: (3, 1), 0x06: (3, 2), 0x0a: (4, 0), 0x02: (4, 1), 0x08: (4, 2)}
TABLES = [0xc82a, 0xc84c, 0xc884, 0xc8c6, 0xc912, 0xc960]
# code -> (cell the trigger is pressed on, direction, hidden id, name from the game's own name table at 0xdac..)
TRIG = {0: (0x20, "R", 0x10, "Roll"), 1: (0x16, "U", 0x24, "VENOM2 (second names list: Shadow)"), 2: (0x12, "U", 0x26, "HULK2 (Orange Hulk)"),
        3: (0x1a, "U", 0x28, "WARMACHINE2 (Gold War Machine)"), 4: (0x0a, "D", 0x2a, "CHUN LI2 (Shadow Lady)"), 5: (0x02, "D", 0x2c, "MORRIGAN2 (Lilith)")}
def path(p, a):
    out = []
    while True:
        v = struct.unpack(">H", p[a:a + 2])[0]
        if v == 0xffff: return out
        out.append(v); a += 2
def step(a, b):
    (r1, c1), (r2, c2) = GRID[a], GRID[b]
    assert abs(r1 - r2) + abs(c1 - c2) == 1, (hex(a), hex(b))
    return "D" if r2 > r1 else "U" if r2 < r1 else "R" if c2 > c1 else "L"
def goto(a, b):
    (r1, c1), (r2, c2) = GRID[a], GRID[b]
    return ("D" if r2 > r1 else "U") * abs(r2 - r1) + ("R" if c2 > c1 else "L") * abs(c2 - c1)
def tokens(p, code):
    ids = path(p, TABLES[code])
    t = goto(0x12, ids[0]) + "".join(step(a, b) for a, b in zip(ids, ids[1:]))
    cell, d, hid, name = TRIG[code]
    t += goto(ids[-1], cell) + d
    return t, ids, hid, name
if __name__ == "__main__":
    p = open(sys.argv[1], "rb").read()
    for code in ([int(sys.argv[2])] if len(sys.argv) > 2 else range(6)):
        t, ids, hid, name = tokens(p, code)
        print(f"code {code} -> id {hid:#x} {name}: BOT_PICK='t:{t}' ({len(ids)} cells in the path)")
