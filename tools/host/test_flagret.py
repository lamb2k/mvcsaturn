#!/usr/bin/env python
"""Regression test (needs the private dumps and the lane's cfg: MVC_CODE_OUT, MVC_DUMPS, LIFT_NATIVE=1 LIFT_RET=1 LIFT_CFG=dyn).
Bug (hostcheck, 2026-11-15): a function entered only through a computed `jmp (aN)` from a flag-returning function was not itself flag-returning,
so its `moveq #0,d0; rts` neither computed Z nor passed it back, and the caller's `bne` used stale flags (host runner IRQ 2986).
Checks on the real code: the dispatch target 0x5183a of the table at 0x1866e (callee 0x18642, caller 0x18254 branches on Z after the call)
is flag-returning, and its lifted text computes fz at the moveq and returns through CCOUT.
usage: test_flagret.py [path/to/lift68k.py]   (default: ../code/lift68k.py; pass the old file to see the test fail)"""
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
for f in (0x18642, 0x5183a):
    r = f in cc
    print(f"f_{f:x} flag-returning: {r}")
    ok &= r
fn, code = L.lift(0x5183a, cc, "mem")
text = "\n".join(code)
moveq = [c for c in code if c.startswith("L51854:;P(0x51854u)")][0]
print("moveq lifted:", moveq)
ok &= "fz=" in moveq
ok &= any(c.startswith("P(0x51856u)") and "CCOUT();return;" in c for c in code)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
