#!/usr/bin/env python3
"""Write the 68000 cost table of the opcode view: one 8 byte record per even address below 0x100000, for the host pacing hook (tools/host/host_kernel.c, env PACETAB).
record: u16 base, u8 kind, u8 size (bytes), s8 arg1, s8 arg2, u16 0.  Kinds: 0 plain, 1 bcc (arg1 extra when taken), 2 dbcc (arg1 cc true extra, arg2 expired extra; 0x7f = dbra),
3 shreg (count in the data register named by the opcode), 4 mulu, 5 muls, 6 divu, 7 divs, 8 scc (arg1 extra when true), 9 bit (dynamic bit number), 10 taken jump (bra, bsr, jmp, jsr, rts).
The output is derived from the program ROM: it goes to MVC_CODE_OUT only, never into git.
usage: cyctab.py OUT.bin"""
import os, pathlib, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import cfg68k as c
import cyc68k

KIND = {"": 0, "bcc": 1, "dbcc": 2, "shreg": 3, "scc": 8, "bit": 9}
END = 0x100000


def main():
    out = bytearray()
    bad = 0
    for a in range(0, END, 2):
        w = struct.unpack(">H", c.OP[a:a + 2])[0]
        ex = struct.unpack(">2H", c.OP[a + 2:a + 6] if a + 6 <= len(c.OP) else b"\0\0\0\0")
        i = c.insn(a)
        size = i.size if i else 2
        try:
            base, kind, arg = cyc68k.cost(w, ex)
        except (ValueError, KeyError):
            base, kind, arg = 0, "", 0
            bad += 1
        a1 = a2 = 0
        k = 0
        if kind == "bcc":
            k, a1 = 1, arg
        elif kind == "dbcc":
            k = 2
            a1 = 0x7f if arg[0] is None else arg[0]
            a2 = arg[1]
        elif kind == "shreg":
            k = 3
            a1 = 2
            a2 = 1 if arg[1] else 0
        elif kind == "mul":
            k = 4 if arg[0] == "mulu" else 5
        elif kind == "div":
            k = 6 if arg[0] == "divu" else 7
        elif kind == "scc":
            k, a1 = 8, arg
        elif kind == "bit":
            k = 9
        else:
            m = i.mnemonic.split(".")[0] if i else ""
            if m in ("bra", "bsr", "jmp", "jsr", "rts", "rte", "rtr"):
                k = 10
        out += struct.pack("<HBBbbH", base, k, size, a1, a2, 0)
    pathlib.Path(sys.argv[1]).write_bytes(out)
    print("table", len(out), "bytes, unmodelled", bad)


if __name__ == "__main__":
    main()
