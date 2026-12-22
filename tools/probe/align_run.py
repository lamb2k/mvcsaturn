#!/usr/bin/env python3
"""Run kit/tools/align_gate.py on the probe with the reviewed cast-site list tools/probe/align_sites.txt.
The kit's load_list splits a line at its first space, but the keys it prints are `file hash` (one space), so no entry can ever match.
This wrapper reads the list with the key as the first two words; the kit is untouched (reported to the owner as a kit bug).
usage: align_run.py [WORK]   default $MVC_WORK or <repo>/../../work/probe (uses probe.elf there); JO env = Jo Engine root"""
import pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "kit/tools"))
import align_gate  # noqa: E402

import os
WORK = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MVC_WORK", str(REPO.parents[1] / "work/probe")))
NM = os.environ["JO"] + "/Compiler/WINDOWS/sh-elf/bin/nm.exe"
orig = align_gate.load_list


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
sys.exit(align_gate.main(["--nm", NM, "--elf", str(WORK / "probe.elf"), "--src", str(REPO / "saturn/probe"),
                          "--sites", str(REPO / "tools/probe/align_sites.txt"), "--report", str(WORK / "align_gate.txt")]))
