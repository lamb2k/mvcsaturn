#!/usr/bin/env python3
"""artwalk: linear-sweep disassembly of the opcode dump to a text file, for grep. usage: aw_sweep.py OPS.BIN OUT.TXT [END_HEX]"""
import sys, capstone
ops = open(sys.argv[1], "rb").read()
end = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x180000
md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_000)
a = 0x400
with open(sys.argv[2], "w") as f:
    while a < end:
        n = 0
        for i in md.disasm(ops[a:a + 12], a, 1):
            f.write("%06x %s %s\n" % (i.address, i.mnemonic, i.op_str)); n = i.size
        a += n if n else 2
