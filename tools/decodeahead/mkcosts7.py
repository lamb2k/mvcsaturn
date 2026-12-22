"""lane vlc2: costs.bin for dsim from the per code cycle dumps (u32 code, rc, total, core) of one decoder, like tools/decodeahead/mkcosts6.py but tolerant of a dump window that is not the base window (MX41: the filler bridging of fit2 moved the code range): codes
of the base window that the dump lacks keep the base (la) figure and are counted. usage: mkcosts7.py base_costs.bin dumpdir out.bin"""
import struct, sys, os
base, dd, out = sys.argv[1:4]
d = open(base, "rb").read(); n = struct.unpack_from("<I", d, 0)[0]; o = 4; res = [struct.pack("<I", n)]; new = 0; miss = []
for _ in range(n):
    id_, wlo, nn = struct.unpack_from("<III", d, o); o += 12
    rc = d[o:o + nn]; o += nn
    cost = [list(struct.unpack_from("<%dI" % nn, d, o + 4 * nn * v)) for v in range(3)]; o += 12 * nn
    pa = [os.path.join(dd, "MX%02d_%s.u32" % (id_, v)) for v in ("cpu", "high", "cart")]
    if all(os.path.exists(p) for p in pa):
        for v, p in enumerate(pa):
            r = struct.unpack("<%dI" % (os.path.getsize(p) // 4), open(p, "rb").read()); seen = 0
            for k in range(len(r) // 4):
                code, rcv, tot, core = r[4 * k: 4 * k + 4]; i = code - wlo
                if 0 <= i < nn: cost[v][i] = tot; seen += 1
            if v == 1 and seen != nn:
                lack = nn - seen; dec = sum(1 for i in range(nn) if rc[i] == 1) 
                miss.append((id_, lack, nn))
        new += 1
    res.append(struct.pack("<III", id_, wlo, nn)); res.append(rc)
    for v in range(3): res.append(struct.pack("<%dI" % nn, *cost[v]))
open(out, "wb").write(b"".join(res)); print("ids replaced:", new, "of", n, "window codes without a dump record (id, lacking, window):", miss)
