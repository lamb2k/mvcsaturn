#!/usr/bin/env python3
"""lane romclass (98): which 68000 instructions of a lift read ROM through the ROM aware read, and which are lifted at all.
usage: rc_lift.py LIFTDIR OUT.json     (LIFTDIR = a lift folder: sh2/c*/lifted_*.c and ovl/g/c*/lifted_*.c)
Writes {"lifted": [addr...], "rdf": [addr...], "fn": {addr: function entry}}: every `P(0x....u);` instruction of the lifted text, and the ones whose statement uses RDF (the ROM aware read, from the census list or the rom_taint pass) or the ROM8/16/32
macros (constant ROM addresses). A site the MAME census (rc_cmp.py) saw reading ROM, that is lifted and not in `rdf`, is a plain read of a ROM address: the zero page, silently zeros on the console.
Outputs stay outside git (game derived addresses)."""
import json
import pathlib
import re
import sys

lift = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])
P = re.compile(r"P\(0x([0-9a-f]+)u\);")
lifted, rdf = set(), set()
fn_of = {}
FN = re.compile(r"^void f_([0-9a-f]+)\(void\)")
files = sorted(list(lift.glob("sh2/c*/lifted_*.c")) + list(lift.glob("ovl/g/c*/lifted_*.c")))
for f in files:
    cur = None
    for line in f.read_text(errors="replace").split("\n"):
        mf = FN.match(line)
        if mf:
            cur = int(mf[1], 16)
        ms = list(P.finditer(line))
        if not ms:
            continue
        for k, m in enumerate(ms):
            a = int(m[1], 16)
            seg = line[m.end(): ms[k + 1].start() if k + 1 < len(ms) else len(line)]
            lifted.add(a)
            fn_of.setdefault(a, cur)
            if "RDF" in seg or "ROM8(" in seg or "ROM16(" in seg or "ROM32(" in seg:
                rdf.add(a)
out.write_text(json.dumps({"lifted": sorted(lifted), "rdf": sorted(rdf), "fn": {str(a): f for a, f in sorted(fn_of.items())}}))
print(len(files), "files", len(lifted), "lifted instructions", len(rdf), "with a ROM aware read")
