#!/usr/bin/env python
"""Regression test (needs the private dumps and the lane's cfg: MVC_CODE_OUT, MVC_DUMPS). hostcheck2, 2026-11-15, host runner IRQ 56612 of the long 1P route.
`jmp $ca4a6(pc,d5.w)` at 0xca440 indexes a table of branch instructions (bra.w slots at 0xca4a6, 4 bytes each). The lifter jumped straight to the branch targets,
so the golden interrupt that landed on the slot instruction at 0xca4a6 could never be placed (the host ran on and diverged). Each case must keep P(slot) before its goto.
usage: test_braslot.py [path/to/lift68k.py]  (pass the old file to see it fail)"""
import importlib.util
import os
import pathlib
import sys

os.environ.update(LIFT_NATIVE="1", LIFT_RET="1", LIFT_CFG="dyn")
src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1] / "code" / "lift68k.py"
sys.path.insert(0, str(src.parent))
sys.argv = [sys.argv[0], "x", "mem"]
spec = importlib.util.spec_from_file_location("lift68k", src)
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
entry = next(f for f in sorted(L.FUNCS) if 0xca440 in L.collect(f)[0])
fn, code = L.lift(entry, L.cc_return_set(), "mem")
line = next(c for c in code if c.startswith("P(0xca440u)"))
print("lifted jump:", line[:200])
ok = "case 0:P(0xca4a6u);" in line and "case 4:P(0xca4aau);" in line
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
