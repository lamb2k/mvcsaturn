#!/usr/bin/env python3
"""68000 instruction timing (clock cycles) from the opcode word: the cost model of the pacing lane (RUNTIME.md section 36).

Source: the Motorola M68000 Programmer's Reference timing tables (effective address calculation, MOVE, standard one and two operand
instructions, shifts, bit operations, MOVEM, branches). The cost is split in a static part and the data dependent parts the lifter
adds where it knows them:
  cost(a) -> (base, kind, arg)
    base  cycles charged when the instruction runs (for Bcc the not taken cost; for DBcc the loop continues cost)
    kind  "" nothing else, "bcc" (arg: extra cycles when taken, may be negative), "dbcc" (arg: (cc true extra, counter expired extra)),
          "shreg" (arg: (per count cycles, size) count is the register value mod 64), "mul" ("mulu"/"muls", arg: extra for the ea),
          "div", "scc" (arg: extra when true), "bit" (dynamic bit number on a data register: +2 when the number is 16 or more)
usage as a tool: cyc68k.py ADDR [COUNT]   prints the cost of the instructions from ADDR. Needs MVC_DUMPS (opcode view) like cfg68k.py."""
import struct


def ea_cost(mode, reg, long_):
    """effective address calculation time (the '+' column of the tables) and the number of extension words"""
    if mode in (0, 1):
        return 0, 0
    if mode in (2, 3):
        return (8 if long_ else 4), 0
    if mode == 4:
        return (10 if long_ else 6), 0
    if mode == 5:
        return (12 if long_ else 8), 1
    if mode == 6:
        return (14 if long_ else 10), 1
    if mode == 7:
        if reg == 0:
            return (12 if long_ else 8), 1
        if reg == 1:
            return (16 if long_ else 12), 2
        if reg == 2:
            return (12 if long_ else 8), 1
        if reg == 3:
            return (14 if long_ else 10), 1
        if reg == 4:
            return (8 if long_ else 4), (2 if long_ else 1)
    raise ValueError("ea")


DST_EXTRA_BW = {0: 0, 1: 0, 2: 4, 3: 4, 4: 4, 5: 8, 6: 10}
DST_EXTRA_L = {0: 0, 1: 0, 2: 8, 3: 8, 4: 8, 5: 12, 6: 14}


def dst_extra(mode, reg, long_):
    if mode == 7:
        return ((12 if reg == 0 else 16) if long_ else (8 if reg == 0 else 12))
    return (DST_EXTRA_L if long_ else DST_EXTRA_BW)[mode]


def is_regdirect_or_imm(mode, reg):
    return mode in (0, 1) or (mode == 7 and reg == 4)


def cost(w, ext):
    """w: opcode word, ext: the following 16 bit words (at least 2). Returns (base, kind, arg)."""
    top = w >> 12
    mode, reg = (w >> 3) & 7, w & 7
    sz = (w >> 6) & 3
    if top == 0:
        if w & 0x100:                                   # dynamic bit ops and movep
            if mode == 1:                               # movep
                return (24 if (w & 0x40) else 16), "", 0
            t = (w >> 6) & 3
            if mode == 0:
                return (6, "bit", 0) if t == 0 else ({1: 8, 2: 10, 3: 8}[t], "bit", 0)
            e, _ = ea_cost(mode, reg, False)
            return (4 if t == 0 else 8) + e, "", 0
        g = (w >> 9) & 7
        if g == 4:                                      # static bit ops
            t = (w >> 6) & 3
            if mode == 0:
                return {0: 10, 1: 12, 2: 14, 3: 12}[t], "", 0
            e, _ = ea_cost(mode, reg, False)
            return (8 if t == 0 else 12) + e, "", 0
        if (w & 0x3f) == 0x3c and g in (0, 1, 5):       # ori/andi/eori to ccr or sr
            return 20, "", 0
        long_ = sz == 2
        if g == 6:                                      # cmpi
            if mode == 0:
                return (14 if long_ else 8), "", 0
            e, _ = ea_cost(mode, reg, long_)
            return (12 if long_ else 8) + e, "", 0
        if mode == 0:                                   # ori andi subi addi eori
            return (16 if long_ else 8), "", 0
        e, _ = ea_cost(mode, reg, long_)
        return (20 if long_ else 12) + e, "", 0
    if top in (1, 2, 3):
        long_ = top == 2
        se, _ = ea_cost(mode, reg, long_)
        dmode, dreg = (w >> 6) & 7, (w >> 9) & 7
        return 4 + se + dst_extra(dmode, dreg, long_), "", 0
    if top == 4:
        if w == 0x4e70:
            return 132, "", 0
        if w == 0x4e71:
            return 4, "", 0
        if w == 0x4e72:
            return 4, "", 0
        if w in (0x4e73, 0x4e77):
            return 20, "", 0
        if w == 0x4e75:
            return 16, "", 0
        if w == 0x4e76:
            return 4, "", 0
        if (w & 0xfff0) == 0x4e40:
            return 34, "", 0
        if (w & 0xfff8) == 0x4e50:
            return 16, "", 0
        if (w & 0xfff8) == 0x4e58:
            return 12, "", 0
        if (w & 0xfff0) == 0x4e60:
            return 4, "", 0
        if (w & 0xffc0) == 0x4e80 or (w & 0xffc0) == 0x4ec0:     # jsr, jmp
            jsr = (w & 0xffc0) == 0x4e80
            tab = {(2, 0): 8, (5, 0): 10, (6, 0): 14, (7, 0): 10, (7, 1): 12, (7, 2): 10, (7, 3): 14}
            k = (mode, 0) if mode != 7 else (7, reg)
            return tab[k] + (8 if jsr else 0), "", 0
        if (w & 0x1c0) == 0x1c0:                        # lea
            tab = {(2, 0): 4, (5, 0): 8, (6, 0): 12, (7, 0): 8, (7, 1): 12, (7, 2): 8, (7, 3): 12}
            k = (mode, 0) if mode != 7 else (7, reg)
            return tab[k], "", 0
        if (w & 0x1c0) == 0x180:                        # chk
            e, _ = ea_cost(mode, reg, False)
            return 10 + e, "", 0
        if (w & 0xf00) == 0x200 or (w & 0xf00) == 0x000 or (w & 0xf00) == 0x400 or (w & 0xf00) == 0x600:
            if sz == 3:                                 # move from sr / to ccr / to sr
                if (w & 0xf00) == 0x000:
                    if mode == 0:
                        return 6, "", 0
                    e, _ = ea_cost(mode, reg, False)
                    return 8 + e, "", 0
                e, _ = ea_cost(mode, reg, False)
                return 12 + e, "", 0
            long_ = sz == 2                             # negx clr neg not
            if mode == 0:
                return (6 if long_ else 4), "", 0
            e, _ = ea_cost(mode, reg, long_)
            return (12 if long_ else 8) + e, "", 0
        if (w & 0xff80) == 0x4880 or (w & 0xff80) == 0x4c80:    # movem and ext
            if (w & 0xfff8) in (0x4880, 0x48c0) and mode == 0:
                return 4, "", 0
            long_ = bool(w & 0x40)
            n = bin(ext[0]).count("1")
            if w & 0x400:                               # memory to registers
                base = {(2, 0): 12, (3, 0): 12, (5, 0): 16, (6, 0): 18, (7, 0): 16, (7, 1): 20, (7, 2): 16, (7, 3): 18}
            else:
                base = {(2, 0): 8, (4, 0): 8, (5, 0): 12, (6, 0): 14, (7, 0): 12, (7, 1): 16}
            k = (mode, 0) if mode != 7 else (7, reg)
            return base[k] + n * (8 if long_ else 4), "", 0
        if (w & 0xff00) == 0x4800 and sz == 0:          # nbcd
            if mode == 0:
                return 6, "", 0
            e, _ = ea_cost(mode, reg, False)
            return 8 + e, "", 0
        if (w & 0xfff8) == 0x4840:                      # swap
            return 4, "", 0
        if (w & 0xffc0) == 0x4840:                      # pea
            tab = {(2, 0): 12, (5, 0): 16, (6, 0): 20, (7, 0): 16, (7, 1): 20, (7, 2): 16, (7, 3): 20}
            k = (mode, 0) if mode != 7 else (7, reg)
            return tab[k], "", 0
        if (w & 0xff00) == 0x4a00:                      # tst, tas, illegal
            if w == 0x4afc:
                return 34, "", 0
            if sz == 3:
                if mode == 0:
                    return 4, "", 0
                e, _ = ea_cost(mode, reg, False)
                return 10 + e, "", 0
            e, _ = ea_cost(mode, reg, sz == 2)
            return 4 + e, "", 0
        raise ValueError("op4 %04x" % w)
    if top == 5:
        if sz == 3:
            if mode == 1:                               # dbcc
                cc = (w >> 8) & 15
                if cc == 1:                             # dbra
                    return 10, "dbcc", (None, 4)
                return 10, "dbcc", (2, 4)
            if mode == 0:
                return 4, "scc", 2
            e, _ = ea_cost(mode, reg, False)
            return 8 + e, "", 0
        long_ = sz == 2
        if mode == 0:
            return (8 if long_ else 4), "", 0
        if mode == 1:
            return 8, "", 0
        e, _ = ea_cost(mode, reg, long_)
        return (12 if long_ else 8) + e, "", 0
    if top == 6:
        cc = (w >> 8) & 15
        if cc == 0:
            return 10, "", 0                            # bra
        if cc == 1:
            return 18, "", 0                            # bsr
        if (w & 0xff) == 0:
            return 12, "bcc", -2                        # word displacement: 12 not taken, 10 taken
        return 8, "bcc", 2
    if top == 7:
        return 4, "", 0
    if top in (8, 9, 0xb, 0xc, 0xd):
        opm = (w >> 6) & 7
        if top == 8 and opm == 3:
            e, _ = ea_cost(mode, reg, False)
            return 76 + e, "div", ("divu", e)           # typical, the lifter refines with the operands
        if top == 8 and opm == 7:
            e, _ = ea_cost(mode, reg, False)
            return 120 + e, "div", ("divs", e)
        if top == 0xc and opm == 3:
            e, _ = ea_cost(mode, reg, False)
            return 38 + e, "mul", ("mulu", e)
        if top == 0xc and opm == 7:
            e, _ = ea_cost(mode, reg, False)
            return 38 + e, "mul", ("muls", e)
        if (top == 8 and (w & 0x1f0) == 0x100) or (top == 0xc and (w & 0x1f0) == 0x100):     # sbcd abcd
            return (6 if not (w & 8) else 18), "", 0
        if top == 0xc and (w & 0x130) == 0x100 and opm in (5, 6) and (w & 0xf8) in (0x40, 0x48, 0x88):   # exg
            return 6, "", 0
        if top in (9, 0xd) and opm in (3, 7):           # suba adda
            long_ = opm == 7
            e, _ = ea_cost(mode, reg, long_)
            return (6 if long_ else 8) + e + (2 if long_ and is_regdirect_or_imm(mode, reg) else 0), "", 0
        if top in (9, 0xd) and (w & 0x130) == 0x100 and opm < 3:   # subx addx
            long_ = opm == 2
            if not (w & 8):
                return (8 if long_ else 4), "", 0
            return (30 if long_ else 18), "", 0
        if top == 0xb:
            if opm in (3, 7):                           # cmpa
                long_ = opm == 7
                e, _ = ea_cost(mode, reg, long_)
                return 6 + e, "", 0
            if (w & 0x138) == 0x108 and opm in (4, 5, 6):   # cmpm
                return (20 if opm == 6 else 12), "", 0
            if opm >= 4:                                # eor Dn,<ea>
                long_ = opm == 6
                if mode == 0:
                    return (8 if long_ else 4), "", 0
                e, _ = ea_cost(mode, reg, long_)
                return (12 if long_ else 8) + e, "", 0
            long_ = opm == 2                            # cmp <ea>,Dn
            e, _ = ea_cost(mode, reg, long_)
            return (6 if long_ else 4) + e, "", 0
        long_ = opm in (2, 6)
        e, _ = ea_cost(mode, reg, long_)
        if opm < 3:                                     # <ea>,Dn
            return (6 if long_ else 4) + e + (2 if long_ and is_regdirect_or_imm(mode, reg) else 0), "", 0
        return (12 if long_ else 8) + e, "", 0          # Dn,<ea>
    if top == 0xe:
        if sz == 3:                                     # memory shift by one
            e, _ = ea_cost(mode, reg, False)
            return 8 + e, "", 0
        long_ = sz == 2
        base = 8 if long_ else 6
        if w & 0x20:                                    # count in a data register
            return base, "shreg", (2, long_)
        n = (w >> 9) & 7
        return base + 2 * (n if n else 8), "", 0
    return 34, "", 0                                    # line A and line F exceptions


def ext_words(w):
    """number of extension words of the instruction, for a sanity check against the disassembler"""
    return None


if __name__ == "__main__":
    import os, pathlib, sys
    dump = pathlib.Path(os.environ["MVC_DUMPS"]) / "ops.bin"
    op = dump.read_bytes()
    a = int(sys.argv[1], 16)
    for _ in range(int(sys.argv[2]) if len(sys.argv) > 2 else 20):
        w = struct.unpack(">H", op[a:a + 2])[0]
        ex = struct.unpack(">2H", op[a + 2:a + 6])
        print(f"{a:6x} {w:04x} {cost(w, ex)}")
        a += 2
