#!/usr/bin/env python3
"""mvtitle_check.py CUE: run mvy.title_copy on the image and compare the copy with the original byte for byte: only the 112 bytes at 0x60 (the game name of the disc header) may differ. Exit 1 otherwise. (Lane master, owner rule 2026-11-18.)"""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("MV_YMIR", ".")
sys.argv0 = sys.argv[0]
import importlib.util
# mvy imports wincap and memscan from the Ymir folder (MV_YMIR); the check needs only title_copy, so read the function out of the source
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mvy.py")).read()
i = src.index("def title_copy"); j = src.index("def syms")
ns = {"os": os, "re": re}; exec(src[i:j], ns)
cue = sys.argv[1]
with tempfile.TemporaryDirectory() as d:
    ns["title_copy"](cue, d, "MvC master: check image route switch tag")
    m = re.search(r'FILE "([^"]+)"', open(cue).read())
    a = open(os.path.join(os.path.dirname(os.path.abspath(cue)), m.group(1)), "rb").read(); b = open(d + "/title.iso", "rb").read()
    diff = [k for k in range(len(a)) if a[k] != b[k]] if len(a) == len(b) else None
    print("sizes", len(a), len(b), "differing bytes", None if diff is None else len(diff), "first", None if not diff else hex(diff[0]), "last", None if not diff else hex(diff[-1]))
    ok = diff is not None and (not diff or (diff[0] >= 0x60 and diff[-1] < 0x60 + 112))
    print("OK: only the game name field differs" if ok else "FAIL")
    sys.exit(0 if ok else 1)
