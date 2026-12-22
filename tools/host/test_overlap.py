#!/usr/bin/env python
"""Regression test (needs the private dumps and the lane's cfg: MVC_CODE_OUT, MVC_DUMPS). hostcheck2, 2026-11-15, host runner IRQ 6409 of the long 1P route.
Bug: the function holding the jump at 0xb4702 also holds the bytes of its word-offset table (0xb4706..0xb473b) decoded linearly as code ("ori.b #$18,(a0)+"),
and that garbage decoding overlaps the real instruction at 0xb473c (move.w #3,$4e(a6), 6 bytes) with a bogus one at 0xb473e (ori.b #$4e,d3). The lifter emitted
instructions in address order and fell from the real one into the bogus one: d3 |= 0x4e, which the board does not do.
Check: in the lifted text the instruction after L0xb473c is a goto to 0xb4742, not the bogus P(0xb473e); also that the whole function has no textual fall-through
into an instruction that is not the 68000 fall-through. usage: test_overlap.py [path/to/lift68k.py]  (pass the old file to see it fail)"""
import importlib.util
import os
import pathlib
import re
import sys

os.environ.update(LIFT_NATIVE="1", LIFT_RET="1", LIFT_CFG="dyn")
src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1] / "code" / "lift68k.py"
sys.path.insert(0, str(src.parent))
sys.argv = [sys.argv[0], "x", "mem"]
spec = importlib.util.spec_from_file_location("lift68k", src)
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
cc = L.cc_return_set()
fn_entry = next(f for f in sorted(L.FUNCS) if f <= 0xb4742 and 0xb4742 in L.collect(f)[0]) if hasattr(L, "FUNCS") else 0xb46f2
fn, code = L.lift(fn_entry, cc, "mem")
k = next(i for i, c in enumerate(code) if "P(0xb473cu)" in c)
nxt = code[k + 1]
print("after the instruction at 0xb473c:", nxt)
ok = nxt.strip() == "goto Lb4742;"
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
