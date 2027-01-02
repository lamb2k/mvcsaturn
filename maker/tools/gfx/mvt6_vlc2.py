#!/usr/bin/env python3
"""lane vlc2 (2026-11-18, docs/notes/RUNTIME.md section 62): MVT6 file -> the same file with SH2ZAM vlc-2 decode tables ("layout 1").
The tile stream, the index, the dictionary and the segments are untouched byte for byte; only the table section of the head is rewritten:
  * first level of 2^W entries as two byte arrays (S, F): F = 4 * len (MVT6: 4 * (len - 1)), or 64 + 4 * xb for a code longer than W (MVT6: 0x80 | xb << 4 | offset >> 8) with S = g, the group at byte 4 * g of the table;
  * a group is 2^xb entries of two bytes (symbol, 4 * len), len counted from the first bit (MVT6: the same pair with 4 * (len - 1)), groups follow the first level, largest first, ties by first level index;
  * row symbols: R' = right class * 4 + left class instead of left * 4 + right (the 16 row tables are in the order of R'), so the decoder reads the left half from the low bits;
  * the pair blocks follow the map, and a map entry is the signed 16 bit distance from the middle of the map to its block;
  * every table is one contiguous byte block (first level + its groups): the dictionary table is followed by its own groups (MVT6 kept them behind the pair blocks); a cluster block that the map never names is dropped.
Same bits on the stream: vlc-2 reads the LSB first stream of vlc-1, which is what MVT6 stores. Params word byte 3 = 1 marks the layout (0 = MVT6 as written by mvt6_build.py). The 68 byte second level index of the RAM block is not needed.
usage: mvt6_vlc2.py IN.BIN OUT.BIN [--check] | mvt6_vlc2.py --dir INDIR OUTDIR [--check]. --check decodes every tile of the result with an independent bit walker (read1) and compares with the MVT6 reader of mvt6_build.py."""
import os, sys, struct


def _builder():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import mvt6_build
        return mvt6_build
    finally:
        sys.path.remove(os.path.dirname(os.path.abspath(__file__)))

GRP_MAX_START = 1020


def u16(T, o): return (T[o] << 8) | T[o + 1]


def hdr(blob):
    (magic, fid, nseg, nidx, dict_off, seg_off, len_off, grp_off, tab_off, bits_off, fb, ntile, nd, K, params, tab_bytes) = struct.unpack_from(">4s15I", blob, 0)
    return dict(magic=magic, tab_off=tab_off, bits_off=bits_off, K=K, params=params, tab_bytes=tab_bytes, nd=nd)


def convert_table(first_S, first_F, pool, W):
    """MVT6 table (S, N arrays of 2^W, pool u16 list) -> vlc-2 table bytes"""
    n = 1 << W; groups = []   # (pre, off, xb)
    S = list(first_S); F = [0] * n
    for e in range(n):
        N = first_F[e]
        if N & 0x80: groups.append((e, S[e] + ((N & 15) << 8), (N >> 4) & 7))
        else: F[e] = N + 4
    order = sorted(groups, key=lambda g: (-g[2], g[0])); body = bytearray(); at = 2 * n
    for pre, off, xb in order:
        assert at % 4 == 0 and at // 4 <= 255, ("group start", at)
        for k in range(1 << xb):
            ent = pool[off + k]; sym, nn = ent >> 8, ent & 255
            assert not nn & 0x80
            body += bytes([sym, nn + 4])
        S[pre] = at // 4; F[pre] = 64 + 4 * xb; at += 2 << xb
    return bytes(S) + bytes(F) + bytes(body)


def convert(blob):
    B = _builder()
    h = hdr(blob)
    assert h["magic"] == b"MVT6" and (h["params"] >> 24) == 0, "not an MVT6 layout 0 file"
    tab_off, tab_bytes, K = h["tab_off"], h["tab_bytes"], h["K"]
    W1 = h["params"] & 255; WR = (h["params"] >> 8) & 255; WD = (h["params"] >> 16) & 255
    row_o, dict_o, pair_o, acl_o, map_o, l2i_o = struct.unpack_from(">6I", blob, 64)
    T = blob[tab_off:tab_off + tab_bytes]
    dpool = struct.unpack_from(">I", T, l2i_o + 4 * 16)[0]
    out = bytearray()
    new = {}
    # rows: no second level
    new["row"] = len(out)
    # row symbol R = left class * 4 + right class (MVT6) becomes R' = right class * 4 + left class (layout 1), so that the decoder takes the left half's class from the low bits without a swap; the tables are in the order of the new symbol, S = 4 * R'
    sw = lambda R: ((R & 3) << 2) | (R >> 2)
    for c in range(16):
        b = row_o + sw(c) * (2 << WR)
        S0 = [4 * sw(T[b + e] >> 2) for e in range(1 << WR)]; assert all(T[b + e] % 4 == 0 and T[b + e] < 64 for e in range(1 << WR))
        t = convert_table(S0, T[b + (1 << WR):b + (2 << WR)], [], WR); assert len(t) == 2 << WR; out += t
    # dictionary: S, N then its pool (pool at dpool, runs to the aclass table, entries used only)
    new["dict"] = len(out)
    def used_pool(b, W, poolbase):
        need = 0
        for e in range(1 << W):
            N = T[b + (1 << W) + e]
            if N & 0x80: need = max(need, T[b + e] + ((N & 15) << 8) + (1 << ((N >> 4) & 7)))
        return [u16(T, poolbase + 2 * i) for i in range(need)]
    out += convert_table(T[dict_o:dict_o + (1 << WD)], T[dict_o + (1 << WD):dict_o + (2 << WD)], used_pool(dict_o, WD, dpool), WD)
    # layout of the rest: ACLASS (256 B) | MAP (256 s16, 512 B) | pair blocks. A map entry is the signed 16 bit distance from the middle of the map (map + 256) to the block, so the decoder gets a table pointer with one
    # sign extending word load and one add of the map pointer it already holds (no separate pair base register; the caller trick of SH2ZAM VLC2.md taken one step further)
    mp = [u16(T, map_o + 2 * i) for i in range(256)]
    while len(out) & 3: out += b"\0"
    new["aclass"] = len(out); out += T[acl_o:acl_o + 256]
    new["map"] = len(out); mid = new["map"] + 256; out += bytes(512)
    new["pair"] = len(out); newblk = {}
    for o in sorted(set(mp)):
        b = pair_o + o
        pl = used_pool(b, W1, b + (2 << W1))
        newblk[o] = len(out)
        out += convert_table(T[b:b + (1 << W1)], T[b + (1 << W1):b + (2 << W1)], pl, W1)
    for k, o in enumerate(mp):
        d = newblk[o] - mid; assert -32768 <= d < 32768, d
        struct.pack_into(">h", out, new["map"] + 2 * k, d)
    while len(out) & 3: out += b"\0"
    # new head: same index data, table section replaced, bits_off may shrink or grow by whole SECT
    dict_off, seg_off, len_off, grp_off = struct.unpack_from(">4I", blob, 16)
    head_len = tab_off + len(out); bits_off = (head_len + B.SECT - 1) // B.SECT * B.SECT
    fb = struct.unpack_from(">I", blob, 40)[0]; stream_len = fb - h["bits_off"]; stream = blob[h["bits_off"]:h["bits_off"] + stream_len]
    nb = bytearray(bits_off); nb[:tab_off] = blob[:tab_off]; nb[tab_off:tab_off + len(out)] = out
    file_bytes = (bits_off + stream_len + B.SECT - 1) // B.SECT * B.SECT
    struct.pack_into(">I", nb, 36, bits_off); struct.pack_into(">I", nb, 40, file_bytes)
    struct.pack_into(">I", nb, 56, (h["params"] & 0xffffff) | (1 << 24)); struct.pack_into(">I", nb, 60, len(out))
    struct.pack_into(">6I", nb, 64, new["row"], new["dict"], new["pair"], new["aclass"], new["map"], 0)
    res = bytes(nb) + stream
    res += bytes(file_bytes - len(res))
    return res + bytes(-len(res) % 4096)


def read1(blob):
    """independent reference reader of layout 1: a bit walker, tables as stored (field 4 * len, escape 64 + 4 * xb, groups at byte 4 * g), no lengths. -> tile(code) -> 128 B | None"""
    return _reader(blob, 1)


def read2(blob):
    """Read the interleaved flag/symbol tables used by MVT6_PAIR on Saturn."""
    return _reader(blob, 2)


def _reader(blob, layout):
    (magic, fid, nseg, nidx, dict_off, seg_off, len_off, grp_off, tab_off, bits_off, fb, ntile, nd, K, params, tab_bytes) = struct.unpack_from(">4s15I", blob, 0)
    if magic != b"MVT6" or (params >> 24) != layout:
        raise ValueError("expected MVT6 layout %d" % layout)
    row_o, dict_o, pair_o, acl_o, map_o, _ = struct.unpack_from(">6I", blob, 64)
    W1 = params & 255; WR = (params >> 8) & 255; WD = (params >> 16) & 255
    hd = list(struct.unpack_from(">%dI" % nd, blob, dict_off))
    segs = [struct.unpack_from(">III", blob, seg_off + 12 * i) for i in range(nseg)]
    lens = blob[len_off:len_off + nidx]; grp = struct.unpack_from(">%dI" % ((nidx + 15) // 16), blob, grp_off)
    T = blob[tab_off:tab_off + tab_bytes]
    ACL = [0] * 256
    for k in range(256): ACL[(k + 128) & 255] = ((T[acl_o + k] ^ 128) - 128) + 128
    MAP = [struct.unpack_from(">h", T, map_o + 2 * i)[0] for i in range(256)]
    stream = blob[bits_off:]
    def bits(bp, n):
        x = 0
        for i in range(n): x |= ((stream[(bp + i) >> 3] >> ((bp + i) & 7)) & 1) << i
        return x
    def decode(t, W, bp):
        e = bits(bp, W)
        if layout == 2:
            f, S = T[t + 2 * e:t + 2 * e + 2]
        else:
            S, f = T[t + e], T[t + (1 << W) + e]
        if f >= 64:
            xb = (f - 64) // 4; g = t + 4 * S + 2 * bits(bp + W, xb)
            if layout == 2:
                f, S = T[g:g + 2]
            else:
                S, f = T[g:g + 2]
        assert f % 4 == 0 and 4 <= f <= 60, f
        return S, bp + f // 4
    def tile(code):
        for lo, n, k in segs:
            if lo <= code < lo + n:
                i = k + code - lo; ln = lens[i]
                if ln <= 1: return None
                off = grp[i // 16] + sum(lens[(i // 16) * 16:i]); bp = off * 8; h = []; p = 0
                for r in range(16):
                    S, bp = decode(row_o + p * (2 << WR), WR, bp); R = S >> 2; p = R
                    for side in (0, 1):
                        c_ = (R >> (2 * side)) & 3; q = 2 * r + side
                        if c_ == 0: h.append(0)
                        elif c_ == 1: h.append(h[q - 2])
                        elif c_ == 2: s, bp = decode(dict_o, WD, bp); h.append(hd[s])
                        else:
                            ab = h[q - 2] if q >= 2 else 0; lv = (h[q - 1] & 15) if side else 0; v = 0
                            for j in range(4):
                                abyte = (ab >> (24 - 8 * j)) & 255; blk = map_o + 256 + MAP[ACL[abyte] + lv]
                                s, bp = decode(blk, W1, bp)
                                v = (v << 8) | s; lv = s & 15
                            h.append(v)
                assert (bp + 7) // 8 - off == ln, "length byte disagrees with the decoded tile"
                return struct.pack(">32I", *h)
        return None
    return tile


def check_pair(b6, b7):
    B = _builder()
    t6 = B.read(b6); t7 = read1(b7); lo = struct.unpack_from(">I", b6, 88)[0]; hi = struct.unpack_from(">I", b6, 92)[0]; bad = n = 0
    for c in range(lo, hi):
        a = t6(c); b = t7(c); n += 1
        if a != b: bad += 1
    return n, bad


if __name__ == "__main__":
    a = sys.argv[1:]; chk = "--check" in a; a = [x for x in a if x != "--check"]
    if a[0] == "--dir":
        os.makedirs(a[2], exist_ok=True); names = sorted(f for f in os.listdir(a[1]) if f.startswith("MX") and f.endswith(".BIN")); tot = 0
        for f in names:
            b6 = open(os.path.join(a[1], f), "rb").read(); b7 = convert(b6); open(os.path.join(a[2], f), "wb").write(b7)
            msg = "%s %d -> %d bytes (%d -> %d pages)" % (f, len(b6), len(b7), len(b6) // 4096, len(b7) // 4096)
            if chk: n, bad = check_pair(b6, b7); msg += " codes %d bad %d" % (n, bad); assert not bad
            print(msg, flush=True)
    else:
        b6 = open(a[0], "rb").read(); b7 = convert(b6); open(a[1], "wb").write(b7)
        if chk: print(check_pair(b6, b7))
