#!/usr/bin/env python3
"""artwalk: find direct calls and jumps to an address in the opcode dump. usage: aw_xref.py OPS.BIN ADDR..."""
import sys, struct
o = open(sys.argv[1], "rb").read()
T = {int(x, 16) for x in sys.argv[2:]}
for i in range(0, len(o) - 6, 2):
    w = (o[i] << 8) | o[i + 1]
    t = None
    if w in (0x4eb9, 0x4ef9): t = struct.unpack(">I", o[i + 2:i + 6])[0]; k = "jsr" if w == 0x4eb9 else "jmp"
    elif w == 0x4eba or w == 0x4efa: t = i + 2 + struct.unpack(">h", o[i + 2:i + 4])[0]; k = "jsr.pc" if w == 0x4eba else "jmp.pc"
    elif (w >> 8) in (0x61, 0x60):
        d = w & 0xff
        if d == 0: t = i + 2 + struct.unpack(">h", o[i + 2:i + 4])[0]
        elif d not in (0xff,): t = i + 2 + (d - 256 if d > 127 else d)
        k = "bsr" if w >> 8 == 0x61 else "bra"
    elif (w >> 12) == 6 and (w >> 8) != 0x60 and (w >> 8) != 0x61:
        d = w & 0xff
        if d == 0: t = i + 2 + struct.unpack(">h", o[i + 2:i + 4])[0]
        elif d != 0xff: t = i + 2 + (d - 256 if d > 127 else d)
        k = "bcc"
    if t is not None and t in T: print(k, "%x" % i, "->", "%x" % t)
