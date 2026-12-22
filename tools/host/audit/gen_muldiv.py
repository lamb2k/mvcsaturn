#!/usr/bin/env python
"""Cases for the SH2ZAM check: DIVU/DIVS/MULU/MULS d1,d0 over edge and random operands (divisor never zero). Same record format as gen_cases.py.
usage: gen_muldiv.py OUT_DIR [N_PER_OP]"""
import json
import pathlib
import random
import struct
import sys

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 100000
r = random.Random(7)
REC = 112
E32 = [0, 1, 2, 0x7fff, 0x8000, 0xffff, 0x10000, 0x7fffffff, 0x80000000, 0xffffffff, 0xffff8000, 0x00007fff, 0xfffe0000, 0x7fff0000, 0x80008000, 0x8000ffff]
E16 = [1, 2, 3, 0x7fff, 0x8000, 0xffff, 0xfffe, 0x8001, 0x100, 0xff, 0x7ffe]
blob, names = bytearray(), []
for op, code in (("divu", "80c1"), ("divs", "81c1"), ("mulu", "c0c1"), ("muls", "c1c1")):
    for _ in range(N):
        n = r.choice(E32) if r.random() < 0.4 else r.getrandbits(32 if r.random() < 0.6 else r.randrange(8, 32))
        d = (r.choice(E16) if r.random() < 0.4 else (r.getrandbits(16) or 1))
        if op.startswith("div") and r.random() < 0.5:     # keep many quotients in range
            d = r.choice(E16) if r.random() < 0.3 else r.randrange(1, 0x10000)
            n = (r.getrandbits(32) % (d << 15 | 1)) if op == "divu" else n
        d |= r.getrandbits(16) << 16 if r.random() < 0.3 else 0
        regs = [n, d] + [0] * 13
        ccr = r.getrandbits(5)
        c = bytes.fromhex(code)
        blob.extend(struct.pack(">B10sxH", len(c), c.ljust(10, b"\0"), ccr) + struct.pack(">15I", *regs) + bytes(32) + bytes(REC - 106))
        names.append([op, op, code])
(out / "cases.bin").write_bytes(bytes(blob))
json.dump(names, open(out / "cases.json", "w"))
print("cases", len(names))
