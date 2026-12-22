#!/usr/bin/env python
"""Regression test (needs the private dumps and the lane's cfg: MVC_CODE_OUT, MVC_DUMPS, LIFT_NATIVE=1 LIFT_RET=1 LIFT_CFG=dyn).
Bug (runtime lane, 2026-11-16, found by the long route full1p_boss at IRQ 124,719 and by the Saturn run): the loop at 0x27bcc calls
`jsr $27bde(pc,d0.w)` (a pc-relative table, lifted as a switch of calls) and branches on Z with `bne` at 0x27bd4. The callee 0x27c70 ends in
`moveq #0,d0; rts` at 0x27c82. cc_return_set() looked only at `jsr` with an absolute or (aN) target, so the table targets were not flag-returning:
the moveq computed no Z, the rts passed none, and the caller's bne used stale flags (the loop ended early, the host golden IRQ could not be placed).
Checks: the four table targets are flag-returning and 0x27c70's moveq computes fz and returns through CCOUT.
usage: test_jsrtable.py [path/to/lift68k.py]   (default: ../code/lift68k.py; pass the old file to see the test fail)"""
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
cc = L.cc_return_set()
ok = True
for f in (0x27be6, 0x27c70, 0x27c86, 0x27cd2):
    r = f in cc
    print(f"f_{f:x} flag-returning: {r}")
    ok &= r
fn, code = L.lift(0x27c70, cc, "mem")
moveq = [c for c in code if c.startswith("L27c82:;P(0x27c82u)")][0]
print("moveq lifted:", moveq)
ok &= "fz=" in moveq
ok &= any(c.startswith("P(0x27c84u)") and "CCOUT();return;" in c for c in code)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
