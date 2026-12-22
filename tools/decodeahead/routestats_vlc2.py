"""lane vlc2: per tile cycles of the tiles the routes decode (dsim dumpdec requests of the 25 routes, work/memoadopt/dec/*.dec: u32 key, flip, file index), under two costs files.
usage: routestats.py old_costs.bin new_costs.bin  -> mean, p50, p95 per placement (variant 0 cpu only, 1 cache + tables in high RAM, 2 cache + tables in the cart)"""
import struct, sys, glob, os, numpy as np
def load(p):
    d = open(p, "rb").read(); n = struct.unpack_from("<I", d, 0)[0]; o = 4; fl = []
    for _ in range(n):
        id_, wlo, nn = struct.unpack_from("<III", d, o); o += 12
        rc = np.frombuffer(d[o:o + nn], dtype=np.int8); o += nn
        c = [np.frombuffer(d[o + 4 * nn * v:o + 4 * nn * (v + 1)], dtype="<u4") for v in range(3)]; o += 12 * nn
        fl.append((id_, wlo, nn, rc, c))
    return fl
A = load(sys.argv[1]); B = load(sys.argv[2])
def rd(f):
    a = np.fromfile(f, dtype="<u4"); return a[:len(a) // 3 * 3].reshape(-1, 3)
recs = np.concatenate([rd(f) for f in sorted(glob.glob(os.environ["DEC_DIR"] + "/*.dec"))])
print("requests", len(recs))
names = ["cpu only", "cache, tables in high RAM", "cache, tables in the cart"]
def costs(F, v):
    out = np.zeros(len(recs), dtype=np.float64); ok = np.zeros(len(recs), bool)
    for i, (id_, wlo, nn, rc, c) in enumerate(F):
        m = recs[:, 2] == id_
        idx = recs[m, 0].astype(np.int64) - wlo
        good = (idx >= 0) & (idx < nn)
        sub = np.zeros(m.sum()); sub[good] = c[v][idx[good]]
        out[m] = sub; ok[np.flatnonzero(m)[good]] = True
    return out, ok
for v in range(3):
    a, oka = costs(A, v); b, okb = costs(B, v); ok = oka & okb & (a > 0) & (b > 0)
    a = a[ok]; b = b[ok]
    print("%-28s n %d  old mean %.0f p50 %.0f p95 %.0f p99 %.0f | new mean %.0f p50 %.0f p95 %.0f p99 %.0f | mean %.1f%% p95 %.1f%%" % (names[v], len(a), a.mean(), np.percentile(a, 50), np.percentile(a, 95), np.percentile(a, 99), b.mean(), np.percentile(b, 50), np.percentile(b, 95), np.percentile(b, 99), 100 * (b.mean() / a.mean() - 1), 100 * (np.percentile(b, 95) / np.percentile(a, 95) - 1)))
