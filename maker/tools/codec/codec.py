#!/usr/bin/env python3
"""Tile codecs for the MvC Saturn port (lane codec, 2026-11-15). Encoders, reference decoders, real-art measurement, export for the C decoders.

Tiles are the Saturn form of a CPS2 sprite tile: 16x16, 4 bpp, 128 B, 16 rows of 8 bytes, pen+1 with CPS2 pen 15 -> 0 (transparent),
left pixel in the high nibble. A tile is also 32 big-endian u32 "halves" (4 bytes = 8 pixels), half h = row * 2 + side.
Every codec decodes ONE tile from its own blob with no per-stream setup; the only shared state is a per-character table (RAM).

  row   the probe lane's row scheme (baseline): u32 header, 2 bits a row (literal 8 B, blank, same as above, solid byte + pad).
  hrd   half-row dictionary. 8 B header, 2 bits a half: 0 zero, 1 same as the half above (2 earlier), 2 dictionary hit (u16 index into
        the character's u32 table), 3 raw (u32 as two u16). Items follow in half order, all u16, tile blob is 2 byte aligned.
  hrw   hrd with the raw case replaced by a word pair: tag 3 = two 12-bit indices into the character's u16 word table (24 bits, 3 B),
        index 0xFFF = escape, the raw u16 follows after the 3 bytes (first word's escape first). Byte stream, padded to even.

Usage:  codec.py measure [--N 4096] [--NW 4095]     real-art sizes per set -> $CODEC_WORK/measure.json (also verifies every tile round trips)
        codec.py export                              blobs for the C decoders -> $CODEC_WORK/export/
env: CODEC_WORK (required). Needs tiles.npy and sets.json from realtiles.py. Nothing here is committed data.
"""
import json, os, sys, struct, collections, argparse
import numpy as np

W = os.environ["CODEC_WORK"]
ZERO8 = b"\0" * 8


def load():
    t = np.load(W + "/tiles.npy")
    j = json.load(open(W + "/sets.json"))
    return t, j["sets"], j["regions"]


def halves_of(tile: bytes):
    return struct.unpack(">32I", tile)


# ---------------------------------------------------------------- row scheme (probe lane baseline)
def row_encode(tile: bytes) -> bytes:
    rows = [tile[r * 8:(r + 1) * 8] for r in range(16)]
    hdr = 0; body = b""; prev = ZERO8
    for r, row in enumerate(rows):
        if row == ZERO8: t = 1
        elif row == prev: t = 2
        elif len(set(row)) == 1 and (row[0] >> 4) == (row[0] & 15): t = 3; body += bytes([row[0], 0])
        else: t = 0; body += row
        hdr = (hdr << 2) | t; prev = row
    return struct.pack(">I", hdr) + body


def row_decode(b: bytes) -> bytes:
    hdr = struct.unpack(">I", b[:4])[0]; p = 4; out = bytearray(); prev = ZERO8
    for r in range(16):
        t = (hdr >> (30 - 2 * r)) & 3
        if t == 0: row = b[p:p + 8]; p += 8
        elif t == 1: row = ZERO8
        elif t == 2: row = prev
        else: row = bytes([b[p]]) * 8; p += 2
        out += row; prev = row
    return bytes(out)


# ---------------------------------------------------------------- shared dictionaries
def need_halves(H):
    """Halves that need a payload (not zero, not same as the half above) over a list of 32-tuples."""
    c = collections.Counter()
    for h in H:
        for i in range(32):
            v = h[i]
            if v and not (i >= 2 and v == h[i - 2]): c[v] += 1
    return c


def build_half_dict(cnt, N, mincount=3):
    top = [v for v, n in cnt.most_common(N) if n >= mincount]
    return top


def build_word_dict(H, hdict, NW):
    hs = set(hdict); c = collections.Counter()
    for h in H:
        for i in range(32):
            v = h[i]
            if v and not (i >= 2 and v == h[i - 2]) and v not in hs:
                c[v >> 16] += 1; c[v & 0xFFFF] += 1
    return [w for w, n in c.most_common(NW) if n >= 3]


# ---------------------------------------------------------------- hrd / hrw (format v2: tag planes)
# Header = two u32 planes, bit 31 = half 0. Plane A: half has a payload. Plane B: no payload -> 0 zero / 1 same as the half above (2 earlier);
# payload -> 0 dictionary hit / 1 raw (hrd) or word pair (hrw).
def planes(h, hidx, kind):
    A = B = 0; tags = []
    for i in range(32):
        v = h[i]
        if v == 0: a, b, t = 0, 0, "z"
        elif i >= 2 and v == h[i - 2]: a, b, t = 0, 1, "s"
        elif v in hidx: a, b, t = 1, 0, "d"
        else: a, b, t = 1, 1, "r"
        A = (A << 1) | a; B = (B << 1) | b; tags.append(t)
    return A, B, tags


def hrd_encode(h, hidx):
    A, B, tags = planes(h, hidx, "hrd"); items = []
    for i in range(32):
        if tags[i] == "d": items.append(struct.pack(">H", 4 * hidx[h[i]]))
        elif tags[i] == "r": items.append(struct.pack(">I", h[i]))
    return struct.pack(">II", A, B) + b"".join(items)


def hrd_decode(b, hd):
    A, B = struct.unpack(">II", b[:8]); p = 8; out = []
    for i in range(32):
        a = (A >> (31 - i)) & 1; bb = (B >> (31 - i)) & 1
        if not a: v = out[i - 2] if bb else 0
        elif bb: v = struct.unpack(">I", b[p:p + 4])[0]; p += 4
        else: v = hd[struct.unpack(">H", b[p:p + 2])[0] // 4]; p += 2
        out.append(v)
    assert p == len(b)
    return struct.pack(">32I", *out)


HRW_HDOFF = 8192   # byte offset of the half table inside the hrw table block (the 4096-entry u16 word table comes first)


def hrw_encode(h, hidx, widx):
    A, B, tags = planes(h, hidx, "hrw"); pairs = bytearray(); refs = []
    for i in range(32):
        v = h[i]
        if tags[i] == "d": refs.append(HRW_HDOFF + 4 * hidx[v])
        elif tags[i] == "r":
            w0, w1 = v >> 16, v & 0xFFFF
            a = widx.get(w0, 0xFFF); c = widx.get(w1, 0xFFF)
            pairs += bytes([a >> 4, ((a & 15) << 4) | (c >> 8), c & 255])
            if a == 0xFFF: pairs += struct.pack(">H", w0)
            if c == 0xFFF: pairs += struct.pack(">H", w1)
    out = struct.pack(">II", A, B) + bytes(pairs)
    if len(out) & 1: out += b"\0"
    return out + b"".join(struct.pack(">H", r) for r in reversed(refs))


def hrw_decode(b, hd, wd):
    A, B = struct.unpack(">II", b[:8]); p = 8; e = len(b); out = []
    for i in range(32):
        a = (A >> (31 - i)) & 1; bb = (B >> (31 - i)) & 1
        if not a: v = out[i - 2] if bb else 0
        elif not bb: e -= 2; v = hd[(struct.unpack(">H", b[e:e + 2])[0] - HRW_HDOFF) // 4]
        else:
            x = (b[p] << 4) | (b[p + 1] >> 4); c = ((b[p + 1] & 15) << 8) | b[p + 2]; p += 3
            if x == 0xFFF: x = struct.unpack(">H", b[p:p + 2])[0]; p += 2
            else: x = wd[x]
            if c == 0xFFF: c = struct.unpack(">H", b[p:p + 2])[0]; p += 2
            else: c = wd[c]
            v = (x << 16) | c
        out.append(v)
    assert p == e or p + 1 == e, (p, e)
    return struct.pack(">32I", *out)


# ---------------------------------------------------------------- set-level encode
def encode_set(tiles, codec, N=4096, NW=4095):
    """tiles: list of 128 B. Returns dict(blobs, tables) where tables are the RAM tables the decoder needs."""
    if codec == "row":
        return dict(blobs=[row_encode(x) for x in tiles], hd=[], wd=[])
    H = [halves_of(x) for x in tiles]
    hd = build_half_dict(need_halves(H), N); hidx = {v: i for i, v in enumerate(hd)}
    if codec == "hrd":
        return dict(blobs=[hrd_encode(h, hidx) for h in H], hd=hd, wd=[])
    wd = build_word_dict(H, hd, NW); widx = {w: i for i, w in enumerate(wd)}
    return dict(blobs=[hrw_encode(h, hidx, widx) for h in H], hd=hd, wd=wd)


def decode_set(enc, codec):
    if codec == "row": return [row_decode(b) for b in enc["blobs"]]
    if codec == "hrd": return [hrd_decode(b, enc["hd"]) for b in enc["blobs"]]
    return [hrw_decode(b, enc["hd"], enc["wd"]) for b in enc["blobs"]]


def table_bytes(enc, codec):
    return 4 * len(enc["hd"]) + 2 * len(enc["wd"])


def clusters(codes, gap=256):
    """Split a sorted code list into contiguous clusters (partner-like groups): a new cluster after a gap larger than `gap` codes."""
    out = []; cur = [codes[0]]
    for c in codes[1:]:
        if c - cur[-1] > gap: out.append(cur); cur = [c]
        else: cur.append(c)
    out.append(cur); return out


def measure(args):
    t, S, R = load()
    res = {}
    names = [k for k in sorted(S) if k.endswith(":obs")] + [k for k in sorted(S) if k.endswith(":reg")] + ["pool", "rare"]
    for codec in ("row", "hrd", "hrw"):
        for k in names:
            tiles = [t[c].tobytes() for c in S[k]]
            raw = 128 * len(tiles)
            if k == "rare":   # partners: one dictionary per contiguous cluster, as a partner would load only its own
                blobs = tb = 0; n_ok = 0; nclu = 0
                for cl in clusters(S[k]):
                    tl = [t[c].tobytes() for c in cl]
                    e = encode_set(tl, codec, min(args.N, 4096), args.NW)
                    assert decode_set(e, codec) == tl, (codec, k, "roundtrip")
                    blobs += sum(len(b) for b in e["blobs"]); tb += table_bytes(e, codec); n_ok += len(tl); nclu += 1
                res[f"{codec}/{k}"] = dict(tiles=len(tiles), raw=raw, blob=blobs, tables=tb, clusters=nclu, exact=n_ok == len(tiles))
            else:
                e = encode_set(tiles, codec, args.N, args.NW)
                assert decode_set(e, codec) == tiles, (codec, k, "roundtrip")
                res[f"{codec}/{k}"] = dict(tiles=len(tiles), raw=raw, blob=sum(len(b) for b in e["blobs"]), tables=table_bytes(e, codec), exact=True)
            r = res[f"{codec}/{k}"]
            print("%-4s %-22s tiles %6d raw %8d blob %8d (%.3f) tables %7d (%.3f) exact %s" % (codec, k, r["tiles"], raw, r["blob"], r["blob"] / raw, r["tables"], r["tables"] / raw, r["exact"]), flush=True)
    json.dump(dict(args=vars(args), results=res), open(W + "/measure.json", "w"), indent=1)


def export(args):
    t, S, R = load()
    os.makedirs(W + "/export", exist_ok=True)
    if not args.sets: args.sets = [k for k in sorted(S) if k.endswith(":obs")] + ["pool", "rare"]
    for codec in ("row", "hrd", "hrw"):
        for k in args.sets:
            tiles = [t[c].tobytes() for c in S[k]]
            e = encode_set(tiles, codec, args.N, args.NW)
            base = f"{W}/export/{codec}_{k.replace(':', '_')}"
            blob = b"".join(e["blobs"]); off = [0]
            for b in e["blobs"]: off.append(off[-1] + len(b))
            open(base + ".blob", "wb").write(blob)
            open(base + ".idx", "wb").write(struct.pack(f">{len(off)}I", *off))
            if codec == "hrw":   # one table block: u16 wd[4096] then u32 hd[N]
                wdp = e["wd"] + [0] * (4096 - len(e["wd"]))
                open(base + ".hd", "wb").write(struct.pack(">4096H", *wdp) + struct.pack(f">{len(e['hd'])}I", *e["hd"]))
            else:
                open(base + ".hd", "wb").write(struct.pack(f">{len(e['hd'])}I", *e["hd"]))
            open(base + ".wd", "wb").write(b"")
            open(f"{W}/export/raw_{k.replace(':', '_')}.bin", "wb").write(b"".join(tiles))
            print(base, len(tiles), len(blob))


def sweep(args):
    """HRD and HRW size against dictionary size on the four worst characters and the pool; plus the lossless ceilings (not random access)."""
    import zlib
    t, S, R = load(); out = {}
    for k in ("Venom:obs", "Gambit:obs", "Zangief:obs", "War-Machine:obs", "pool"):
        tiles = [t[c].tobytes() for c in S[k]]; raw = 128 * len(tiles); out[k] = dict(raw=raw)
        for codec in ("hrd", "hrw"):
            for N in (1024, 2048, 4096, 8192, 16384):
                e = encode_set(tiles, codec, N, 4095)
                assert decode_set(e, codec) == tiles
                out[k][f"{codec}/N{N}"] = dict(blob=sum(len(b) for b in e["blobs"]), tables=table_bytes(e, codec))
        out[k]["zlib9_whole_set"] = len(zlib.compress(b"".join(tiles), 9))
        out[k]["zlib9_per_tile"] = sum(len(zlib.compress(x, 9)) for x in tiles[:2000]) * len(tiles) // min(2000, len(tiles))
        print(k, {a: (b if not isinstance(b, dict) else b["blob"]) for a, b in out[k].items()}, flush=True)
    json.dump(out, open(W + "/sweep.json", "w"), indent=1)


def holdout(args):
    """Dictionary trained on part of a character's tiles, applied to tiles it never saw (a tile the census missed would meet this): HRD, N=4096."""
    t, S, R = load(); out = {}
    for ch in ("Venom", "Gambit", "Zangief", "War-Machine", "Chun-Li"):
        obs = S[ch + ":obs"]; reg = S[ch + ":reg"]; so = set(obs)
        unseen = [c for c in reg if c not in so]
        tr = [t[c].tobytes() for c in obs]
        H = [halves_of(x) for x in tr]
        hd = build_half_dict(need_halves(H), args.N); hidx = {v: i for i, v in enumerate(hd)}
        def size(cs): return sum(len(hrd_encode(halves_of(t[c].tobytes()), hidx)) for c in cs)
        a = size(unseen) / (128 * len(unseen))
        # 2-fold: dictionary from even-index observed tiles, applied to odd ones, and the reverse
        ev = [c for i, c in enumerate(obs) if i % 2 == 0]; od = [c for i, c in enumerate(obs) if i % 2]
        r = []
        for tr_, te_ in ((ev, od), (od, ev)):
            Hh = [halves_of(t[c].tobytes()) for c in tr_]; hd2 = build_half_dict(need_halves(Hh), args.N); hi2 = {v: i for i, v in enumerate(hd2)}
            r.append(sum(len(hrd_encode(halves_of(t[c].tobytes()), hi2)) for c in te_) / (128 * len(te_)))
        selfr = sum(len(hrd_encode(halves_of(t[c].tobytes()), hidx)) for c in obs) / (128 * len(obs))
        out[ch] = dict(unseen_tiles=len(unseen), unseen_ratio=a, self_ratio=selfr, twofold=r)
        print(ch, "dictionary from observed tiles: observed %.3f, region tiles never observed (%d) %.3f; 2-fold on observed (train half, test other half) %.3f / %.3f" % (selfr, len(unseen), a, r[0], r[1]), flush=True)
    json.dump(out, open(W + "/holdout.json", "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--N", type=int, default=4096); ap.add_argument("--NW", type=int, default=4095)
    ap.add_argument("--sets", nargs="*", default=None)
    a = ap.parse_args()
    {"measure": measure, "export": export, "sweep": sweep, "holdout": holdout}[a.cmd](a)
