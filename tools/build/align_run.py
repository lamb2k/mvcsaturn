#!/usr/bin/env python3
"""Run kit/tools/align_gate.py on the platform runtime (rt.elf) with the reviewed cast-site list tools/build/align_sites.txt.
Same wrapper as tools/probe/align_run.py: the kit's load_list splits at the first space but its keys have one, so the list is read with the key as the first two words (kit untouched).
Scans saturn/rt and saturn/gfx sources (hand written); the lifted code is generated and its 32 bit accesses are made alignment safe by tools/build/lift_sh2.py's patch.
usage: align_run.py [WORK]   default $MVC_WORK; env JO = joengine root"""
import os, pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import align_gate  # noqa: E402

WORK = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ["MVC_WORK"])
JO = os.environ["JO"]
NM = JO + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"


def load_list(path):
    out = {}
    if not path:
        return out
    for line in pathlib.Path(path).read_text().splitlines():
        w = line.split(None, 2)
        if len(w) >= 3 and not line.startswith("#"):
            out[w[0] + " " + w[1]] = w[2]
    return out


align_gate.load_list = load_list
sys.exit(align_gate.main(["--nm", NM, "--elf", str(WORK / "rt.elf"), "--src", str(REPO / "saturn/rt"), "--src", str(REPO / "saturn/gfx"),
                          "--sites", str(REPO / "tools/build/align_sites.txt"), "--report", str(WORK / "align_gate.txt")]))
