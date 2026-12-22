#!/usr/bin/env python
"""Exhaustive BCD cases for the audit: ABCD d1,d0 / SBCD d1,d0 for every byte pair and X in {0,1} (Z preset 1), NBCD d0 for every byte and X.
usage: gen_bcd.py OUT_DIR   (same record format as gen_cases.py). Used to find MAME's N and V behaviour for the officially undefined flags."""
import json
import pathlib
import struct
import sys

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
REC = 112
blob, names = bytearray(), []


def add(name, code, d0, d1, x):
    regs = [d0, d1] + [0] * 13
    ccr = (x << 4) | 4
    rec = struct.pack(">B10sxH", len(code), code.ljust(10, b"\0"), ccr) + struct.pack(">15I", *regs) + bytes(32) + bytes(REC - 106)
    blob.extend(rec)
    names.append([name, name.split()[0], code.hex()])


for x in (0, 1):
    for a in range(256):
        for b in range(256):
            add("abcd dn,dn", bytes.fromhex("c101"), b, a, x)      # abcd d1,d0: d0 = d0 + d1 + x  (d0=b, d1=a)
    for a in range(256):
        for b in range(256):
            add("sbcd dn,dn", bytes.fromhex("8101"), b, a, x)
    for a in range(256):
        add("nbcd d0", bytes.fromhex("4800"), a, 0, x)
assert len(blob) == REC * len(names)
(out / "cases.bin").write_bytes(bytes(blob))
json.dump(names, open(out / "cases.json", "w"))
print("cases", len(names))
