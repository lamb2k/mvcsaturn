#!/usr/bin/env python3
"""Small Z80 disassembler (documented opcodes; DD/FD forms for IX/IY, CB, ED). usage: z80dis.py image.bin start end [base]
Used to read the QSound sound driver (Z80 program dumped from MAME, never stored in git). Host tool."""
import sys
R8 = ["B", "C", "D", "E", "H", "L", "(HL)", "A"]
R16 = ["BC", "DE", "HL", "SP"]
R16AF = ["BC", "DE", "HL", "AF"]
CC = ["NZ", "Z", "NC", "C", "PO", "PE", "P", "M"]
ALU = ["ADD A,", "ADC A,", "SUB ", "SBC A,", "AND ", "XOR ", "OR ", "CP "]
ROT = ["RLC", "RRC", "RL", "RR", "SLA", "SRA", "SLL", "SRL"]

def dis(m, pc, base=0):
    """-> (text, length) for the instruction at m[pc]."""
    def b(i): return m[pc + i]
    def w(i): return m[pc + i] | (m[pc + i + 1] << 8)
    def rel(i): return (pc + base + i + 1 + ((b(i) ^ 0x80) - 0x80)) & 0xffff
    op = b(0)
    idx = None; p = 0
    if op in (0xdd, 0xfd):
        idx = "IX" if op == 0xdd else "IY"; p = 1; op = b(1)
    def r8(n, o=1):
        if n == 6 and idx: return "(%s%+d)" % (idx, (b(o) ^ 0x80) - 0x80)
        if idx and n in (4, 5): return idx + ("H" if n == 4 else "L")
        return R8[n]
    def hl(): return idx or "HL"
    if op == 0xcb:
        if idx:
            d = (b(2) ^ 0x80) - 0x80; o2 = b(3); x = o2 >> 6; y = (o2 >> 3) & 7; z = o2 & 7
            t = "(%s%+d)" % (idx, d)
            return ((ROT[y] + " " + t) if x == 0 else ("BIT %d,%s" % (y, t)) if x == 1 else ("RES %d,%s" % (y, t)) if x == 2 else ("SET %d,%s" % (y, t))), 4
        o2 = b(1); x = o2 >> 6; y = (o2 >> 3) & 7; z = o2 & 7
        return ((ROT[y] + " " + R8[z]) if x == 0 else "BIT %d,%s" % (y, R8[z]) if x == 1 else "RES %d,%s" % (y, R8[z]) if x == 2 else "SET %d,%s" % (y, R8[z])), 2
    if op == 0xed:
        o2 = b(1)
        t = {0x44: "NEG", 0x45: "RETN", 0x4d: "RETI", 0x46: "IM 0", 0x56: "IM 1", 0x5e: "IM 2", 0x47: "LD I,A", 0x4f: "LD R,A", 0x57: "LD A,I", 0x5f: "LD A,R",
             0xa0: "LDI", 0xa1: "CPI", 0xa8: "LDD", 0xa9: "CPD", 0xb0: "LDIR", 0xb1: "CPIR", 0xb8: "LDDR", 0xb9: "CPDR", 0xa2: "INI", 0xa3: "OUTI", 0xb2: "INIR", 0xb3: "OTIR", 0x67: "RRD", 0x6f: "RLD"}
        if o2 in t: return t[o2], 2
        if 0x40 <= o2 < 0x80:
            y = (o2 >> 3) & 7; z = o2 & 7
            if z == 0: return "IN %s,(C)" % R8[y], 2
            if z == 1: return "OUT (C),%s" % R8[y], 2
            if z == 2: return ("SBC HL,%s" if not o2 & 8 else "ADC HL,%s") % R16[y >> 1], 2
            if z == 3: return ("LD (%04X),%s" % (w(2), R16[y >> 1]) if not o2 & 8 else "LD %s,(%04X)" % (R16[y >> 1], w(2))), 4
        return "DB ED,%02X" % o2, 2
    x = op >> 6; y = (op >> 3) & 7; z = op & 7; q = y & 1; pp = y >> 1
    n = 1 + p
    if x == 1:
        if op == 0x76: return "HALT", n
        if idx and (y == 6 or z == 6):
            # one operand memory with displacement; the other plain register
            d = (b(2) ^ 0x80) - 0x80
            if y == 6: return "LD (%s%+d),%s" % (idx, d, R8[z]), 3
            return "LD %s,(%s%+d)" % (R8[y], idx, d), 3
        return "LD %s,%s" % (r8(y), r8(z)), n
    if x == 2:
        extra = 1 if (idx and z == 6) else 0
        return ALU[y] + r8(z, 2), n + extra
    if x == 0:
        if z == 0:
            if y == 0: return "NOP", n
            if y == 1: return "EX AF,AF'", n
            if y == 2: return "DJNZ %04X" % rel(p + 1), n + 1
            if y == 3: return "JR %04X" % rel(p + 1), n + 1
            return "JR %s,%04X" % (CC[y - 4], rel(p + 1)), n + 1
        if z == 1:
            if q == 0:
                return "LD %s,%04X" % (hl() if pp == 2 else R16[pp], w(1 + p)), n + 2
            return "ADD %s,%s" % (hl(), hl() if pp == 2 else R16[pp]), n
        if z == 2:
            t = ["LD (BC),A", "LD A,(BC)", "LD (DE),A", "LD A,(DE)"]
            if pp < 2: return t[pp * 2 + q], n
            a = w(1 + p)
            if pp == 2: return ("LD (%04X),%s" % (a, hl()) if q == 0 else "LD %s,(%04X)" % (hl(), a)), n + 2
            return ("LD (%04X),A" % a if q == 0 else "LD A,(%04X)" % a), n + 2
        if z == 3: return ("INC " if q == 0 else "DEC ") + (hl() if pp == 2 else R16[pp]), n
        if z == 4: return "INC " + r8(y, 2), n + (1 if idx and y == 6 else 0)
        if z == 5: return "DEC " + r8(y, 2), n + (1 if idx and y == 6 else 0)
        if z == 6:
            if idx and y == 6: return "LD (%s%+d),%02X" % (idx, (b(2) ^ 0x80) - 0x80, b(3)), 4
            return "LD %s,%02X" % (r8(y, 2), b(1 + p)), n + 1
        if z == 7: return ["RLCA", "RRCA", "RLA", "RRA", "DAA", "CPL", "SCF", "CCF"][y], n
    if x == 3:
        if z == 0: return "RET " + CC[y], n
        if z == 1:
            if q == 0: return "POP " + (hl() if pp == 2 else R16AF[pp]), n
            return ["RET", "EXX", "JP (%s)" % hl(), "LD SP,%s" % hl()][pp], n
        if z == 2: return "JP %s,%04X" % (CC[y], w(1 + p)), n + 2
        if z == 3:
            if y == 0: return "JP %04X" % w(1 + p), n + 2
            if y == 2: return "OUT (%02X),A" % b(1 + p), n + 1
            if y == 3: return "IN A,(%02X)" % b(1 + p), n + 1
            if y == 4: return "EX (SP),%s" % hl(), n
            if y == 5: return "EX DE,HL", n
            if y == 6: return "DI", n
            if y == 7: return "EI", n
        if z == 4: return "CALL %s,%04X" % (CC[y], w(1 + p)), n + 2
        if z == 5:
            if q == 0: return "PUSH " + (hl() if pp == 2 else R16AF[pp]), n
            if y == 1: return "CALL %04X" % w(1 + p), n + 2
        if z == 6: return ALU[y] + "%02X" % b(1 + p), n + 1
        if z == 7: return "RST %02X" % (y * 8), n
    return "DB %02X" % op, 1

if __name__ == "__main__":
    img = open(sys.argv[1], "rb").read() + b"\0" * 8
    a, e = int(sys.argv[2], 16), int(sys.argv[3], 16)
    base = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0
    pc = a
    while pc < e:
        t, n = dis(img, pc - base, base)
        print("%04X  %-14s %s" % (pc, img[pc - base:pc - base + n].hex(), t))
        pc += n
