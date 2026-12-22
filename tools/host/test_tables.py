#!/usr/bin/env python
"""Regression test for the two computed-jump resolver fixes (needs the private dumps: MVC_CODE_OUT, MVC_DUMPS; CFG_MODE=dyn). hostcheck2, 2026-11-15.
1. 0x1aad8 `jsr (a0,d1.w)` after `lea T(pc),a0; movea.l (a0,d0.w),a0; move.w (a0,d0.w),d1`: the one-level word-offset pattern returned None as soon as
   it found the lea (the table at T holds long pointers), so the two-level pattern was never tried. Now both are tried: 0x1b0a8 is a target.
2. 0xb7c86 `jmp (a1)` where `bsr 0xb7f6e` ends `movea.l 0xb7f7c(pc,d0.w),a1; rts`: the code pointers in the table at 0xb7f7c (0x3b32 among them) are targets.
usage: test_tables.py [path/to/cfg68k.py]   (pass the old file to see it fail)"""
import importlib.util
import os
import pathlib
import sys

os.environ.setdefault("CFG_MODE", "dyn")
src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1] / "code" / "cfg68k.py"
sys.path.insert(0, str(src.parent))
sys.argv = [sys.argv[0], "style"]
spec = importlib.util.spec_from_file_location("cfg68k", src)
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
ok = True
r = C.table_from_prev(C.static_prev(0x1aad8, 6), C.insn(0x1aad8).op_str.replace("jsr ", ""))
print("0x1aad8 targets:", len(r[1]) if r else None)
ok &= bool(r) and 0x1b0a8 in r[1]
# the traversal hands over the last six instructions in flow order: rebuild that window for the site at 0xb7c86
window, a = [], 0xb7c70
while a < 0xb7c86:
    i = C.insn(a)
    window.append(i)
    a += i.size
r = C.table_from_prev(window, C.insn(0xb7c86).op_str)
print("0xb7c86 targets:", [hex(x) for x in r[1]] if r else None)
ok &= bool(r) and 0x3b32 in r[1]
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
