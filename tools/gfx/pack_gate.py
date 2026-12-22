#!/usr/bin/env python3
"""VDP2 access cycle gate for pack files (lane gfx 2): read each MVSP pack's recipe (cycle words) and layer pieces, write the spec kit/tools/vdp2_cycle_check.py reads, run it.
usage: pack_gate.py SPECDIR PACK.mvsp|STnn.BIN ...   exit 0 when every pack passes. Banks: A0 0..128K, A1, B0, B1 (128 KB each)."""
import json, os, struct, subprocess, sys
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
bad = 0
for fn in sys.argv[2:]:
    raw = open(fn, "rb").read()
    nrec, rec_off, cram_off, lrs = struct.unpack(">HIII", raw[0x0a:0x18])
    regs = dict(struct.unpack(">HH", raw[rec_off + 4 * i:rec_off + 4 * i + 4]) for i in range(nrec))
    layers = {}
    for L in range(3):
        r = raw[0x20 + L * lrs:0x20 + (L + 1) * lrs]
        banks = set()
        for j in range(4):
            base, nb = struct.unpack(">II", r[0x38 + 8 * j:0x40 + 8 * j])
            if nb:
                banks |= {("A0", "A1", "B0", "B1")[b] for b in range(base // 0x20000, (base + nb - 1) // 0x20000 + 1)}
        layers["nbg%d" % L] = {"colours": 16, "reduction": 1, "map_banks": ["A0"], "cell_banks": sorted(banks)}
    spec = {"cycles": ["0x%04x" % regs[o] for o in range(0x10, 0x20, 2)], "ramctl": regs[0x0e], "layers": layers,
            "profiles": {"all three": [0, 1, 2], "scroll 2+3": [1, 2], "scroll 1+2": [0, 1], "scroll 1+3": [0, 2], "scroll 1": [0], "scroll 2": [1], "scroll 3": [2]}}
    p = os.path.join(out, os.path.basename(fn).split(".")[0] + ".json")
    json.dump(spec, open(p, "w"), indent=1)
    r = subprocess.run([sys.executable, os.path.join(REPO, "kit/tools/vdp2_cycle_check.py"), p], capture_output=True, text=True)
    line = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or ["?"])[-1]
    print(os.path.basename(fn), "exit", r.returncode, line)
    bad += r.returncode != 0
sys.exit(1 if bad else 0)
