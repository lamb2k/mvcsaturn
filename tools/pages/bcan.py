#!/usr/bin/env python3
"""lane pages (RUNTIME 68): granule level view of a fight's ROM reads (HOST byte census of mode 8, host_kernel.c BCMODE8) against the core pack.
usage: bcan.py PACK_DIR BC_FILE...   per file: bytes read, 64 byte granules read, granules in the core pack, granules outside it, pieces (4 KB) holding an outside granule (= frames the runtime needs),
the granules those pieces hold that the fight read (what a granule packed match arena would need) and the pages of both forms."""
import sys
pk = sys.argv[1]
allow = open(pk + "/rompack.allow", "rb").read()
core = {g for g in range(65536) if allow[g * 8] & 1}
for p in sys.argv[2:]:
    b = open(p, "rb").read()
    G = set()
    nb = 0
    for g in range(65536):
        chunk = b[g * 8:(g + 1) * 8]
        if any(chunk): G.add(g); nb += sum(bin(x).count("1") for x in chunk)
    out = G - core
    pieces = {g >> 6 for g in out}
    print("%s: bytes read %d, granules %d (core %d, outside %d), pieces needing a frame %d, outside granules %d = %d pages as a granule arena (64 B granules), frames %d pages" % (p.split("/")[-1], nb, len(G), len(G & core), len(out), len(pieces), len(out), (len(out) * 64 + 4095) // 4096, len(pieces)))
