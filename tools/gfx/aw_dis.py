#!/usr/bin/env python3
"""artwalk: tiny 68000 disassembler over the opcode dump (capstone). usage: aw_dis.py OPS.BIN START [LEN]  (hex)"""
import sys, capstone
ops = open(sys.argv[1], "rb").read()
a = int(sys.argv[2], 16); n = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x100
md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_000)
end = a + n
while a < end:
    got = False
    for i in md.disasm(ops[a:a + 12], a, 1):
        print("%06x  %-24s %s %s" % (i.address, ops[a:a + i.size].hex(), i.mnemonic, i.op_str)); a += i.size; got = True
    if not got:
        print("%06x  %s  ???" % (a, ops[a:a + 2].hex())); a += 2
