#!/usr/bin/env python3
"""Per-function sizes of an SH-2 build of lifted functions (runtime lane 3): nm -S over the chunk objects listed in MVC_CODE_OUT/sh2/objs.txt (or an ELF), symbols f_<hex>.
usage: sizes.py OUT.json [ELF]     env: MVC_CODE_OUT, JO. Output is ROM-derived (function addresses): keep outside git."""
import json, os, pathlib, subprocess, sys
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
out = pathlib.Path(sys.argv[1])
files = [sys.argv[2]] if len(sys.argv) > 2 else (pathlib.Path(os.environ["MVC_CODE_OUT"]) / "sh2" / "objs.txt").read_text().split()
sz = {}
for f in files:
    if f.endswith("dispatch.o"):
        continue
    for l in subprocess.run([NM, "-S", f], capture_output=True, text=True).stdout.splitlines():
        p = l.split()
        if len(p) == 4 and p[2] in "TtWw" and p[3].startswith(("_f_", "f_")):
            h = p[3].split("f_", 1)[1]
            if all(c in "0123456789abcdef" for c in h):
                sz[h] = int(p[1], 16)
out.write_text(json.dumps(sz))
print(len(sz), "functions", sum(sz.values()), "bytes")
