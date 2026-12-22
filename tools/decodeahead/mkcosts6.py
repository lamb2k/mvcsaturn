#!/usr/bin/env python3
"""lane fastcodec: costs.bin for dsim with the MVT6 decoder's per tile cycle counts (MODELLED, SH-2 model).
usage: mkcosts6.py base_costs.bin dumpdir out.bin [id:scale ...]
base_costs.bin = the costs.bin of the la decoder; the ids that have dumpdir/MXnn_{cpu,high,cart}.u32 (records of u32 code, rc, total, core) get the new per code cycles, others keep the la figures.
The window (wlo, n) of an id must be the same in the dump (same rule: 8 codes below the lowest code to 8 above the highest)."""
import struct, sys, os
base, dd, out = sys.argv[1:4]
d = open(base, "rb").read(); n = struct.unpack_from("<I", d, 0)[0]; o = 4; res = [struct.pack("<I", n)]; new = 0
for _ in range(n):
    id_, wlo, nn = struct.unpack_from("<III", d, o); o += 12
    rc = d[o:o + nn]; o += nn
    cost = [d[o + 4 * nn * v: o + 4 * nn * (v + 1)] for v in range(3)]; o += 12 * nn
    pa = [os.path.join(dd, "MX%02d_%s.u32" % (id_, v)) for v in ("cpu", "high", "cart")]
    if all(os.path.exists(p) for p in pa):
        arr = []
        for p in pa:
            r = struct.unpack("<%dI" % (os.path.getsize(p) // 4), open(p, "rb").read()); recs = len(r) // 4
            assert recs == nn, (id_, recs, nn)
            c = [0] * nn
            for k in range(recs):
                code, rcv, tot, core = r[4 * k: 4 * k + 4]; i = code - wlo
                assert 0 <= i < nn
                c[i] = tot
            arr.append(struct.pack("<%dI" % nn, *c))
        cost = arr; new += 1
    res.append(struct.pack("<III", id_, wlo, nn)); res.append(rc); res.extend(cost)
open(out, "wb").write(b"".join(res)); print("ids replaced:", new, "of", n)
