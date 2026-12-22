#!/usr/bin/env python
"""Static check of the host runner's native kernel (host_kernel.c): every instruction of the board's native trap bodies must have a K(pc) point,
because a golden IRQ can land before any instruction where the task's interrupt mask is open (hostcheck 2026-11-15: no K at 0x458 lost the
IRQ placement at 3445). The scheduler's own masked window (0x324..0x33e, 0x34c..0x39c, sr = 0x2600) needs none.
Reads the opcode view from MVC_DUMPS at run time (no ROM bytes in git). usage: check_kpoints.py   Exit 1 on a missing point."""
import os
import pathlib
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
os.environ.setdefault("MVC_CODE_OUT", "")
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("cfg", HERE.parent / "code" / "cfg68k.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
Ks = {int(x, 16) for x in re.findall(r"K\(0x([0-9a-f]+)\)", (HERE / "host_kernel.c").read_text())}
NATIVE_BODIES = [(0x3ae, 0x3e4), (0x3e6, 0x400), (0x40c, 0x42c), (0x454, 0x48c), (0x498, 0x4b2), (0x4be, 0x4ce), (0x4da, 0x4ea), (0x4ec, 0x4fc), (0x500, 0x512)]
bad = []
for lo, hi in NATIVE_BODIES:
    a = lo
    while a < hi:
        i = c.insn(a)
        if a not in Ks:
            bad.append((a, f"{i.mnemonic} {i.op_str}"))
        a += i.size
for a, t in bad:
    print(f"missing K(0x{a:x})  {t}")
print("FAIL" if bad else "PASS", len(bad))
sys.exit(1 if bad else 0)
