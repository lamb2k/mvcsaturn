#!/usr/bin/env python3
"""art75 lane (2026-11-16): writer and reference reader of the MVT4 art file (MXnn.BIN, nn = character index), the disc format for the all-75 percent (T5) fighter art.
MVT4 is MVT3 (mixed_build.py: tile Huffman, hrd blobs, shrunk block textures, scale flag) with a smaller index and block table. Format and loader rules: docs/notes/ART75.md.
 * tile index: one u8 length (bytes) per index slot, 0 = blank tile (nothing stored), plus one u32 stream byte offset per 16 slots; every tile's Huffman bits start on a byte; the scale flag is derived (code >= vtop), the blob length is derived from the blob header;
 * block table: per block one shape byte ((nx-1) << 4 | (ny-1)) and the code delta to the previous block (u8; 255 = escape, u24 follows); blocks sorted by (code, nx, ny); the first slot of a block is the running sum of mx * my of the blocks before it (the loader builds a RAM table at file open);
 * a single scale (every block of the file uses scale 0, the 75 x 75 percent entry of the 16 byte scale table).
layout (big endian): 0 'MVT4' | 4 fid | 8 nseg | 12 nidx | 16 dict_off | 20 seg_off | 24 len_off | 28 grp_off | 32 tab_off | 36 bits_off | 40 file_bytes | 44 ntile | 48 btab_off | 52 nblocks | 56 vtop | 60 btab_bytes
 dict 4,096 u32 (16 KB) | segs: nseg x (u32 lo, u32 count, u32 first index) | len: nidx x u8 | grp: ceil(nidx / 16) x u32 | tab: 8 x (u16 cnt[16], u16 sym[256]) | btab: scale table 16 B then the entries | pad to 2,048 | stream (8 zero bytes after), file padded to 2,048.
MVT5 (--pix left | la): as MVT4, but the raw (dictionary miss) half rows are coded nibble by nibble with a Huffman table chosen by the pixel to the left (16 tables) or by the left and the pixel above (256 tables); field 16 = 64 | mode << 16 (1 left, 2 left+above); tables: 4 byte tables (ctx 0 to 3, 544 B each) then nctx x 8 B of packed 4 bit code lengths.
usage: art75_build.py OUTDIR [--check] [--only ci,..] [--extras F|none] [--pix left|la] [--dict N]   env as mixed_plan.py plus ART75_SCAN. Derived game data: outputs stay outside git."""
import os, sys, struct, argparse, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import numpy as np
import mixed_plan as P, fit_mvt2 as M, art75_lib as L, codec

SECT = 2048; NC = 8; GRP = 16

def canon(Ld):
    cnt = [0] * 16
    for l in Ld.values(): cnt[l] += 1
    sym = sorted(Ld, key=lambda s: (Ld[s], s)); code = 0; codes = {}; k = 0
    for l in range(1, 16):
        for _ in range(cnt[l]):
            s = sym[k]; k += 1; codes[s] = (int(format(code, "0%db" % l)[::-1], 2), l); code += 1
        code <<= 1
    return cnt, sym, codes

PIXN = {"left": 16, "la": 256}

def nib_ctx(mode, left, above): return left if mode == "left" else left * 16 + above

def tile_syms(t, hidx, mode):
    """symbols of one tile as (ctx, sym): ctx 0 A plane bytes, 1 B plane bytes, 2/3 dictionary reference high/low byte, 4..7 raw bytes (MVT4), >= 8: nibble tables (MVT5, ctx 8 + table)"""
    h = codec.halves_of(t); A, B, tags = codec.planes(h, hidx, "hrd"); out = [(0, x) for x in struct.pack(">I", A)] + [(1, x) for x in struct.pack(">I", B)]
    for i in range(32):
        if tags[i] == "d": u = 4 * hidx[h[i]]; out += [(2, u >> 8), (3, u & 255)]
        elif tags[i] == "r":
            if mode is None: out += [(4 + k, x) for k, x in enumerate(struct.pack(">I", h[i]))]
            else:
                above = h[i - 2] if i >= 2 else 0; prev = h[i - 1] if (i & 1) else 0
                for k in range(8):
                    x = (h[i] >> (28 - 4 * k)) & 15
                    left = ((h[i] >> (32 - 4 * k)) & 15) if k else (prev & 15)
                    ab = (above >> (28 - 4 * k)) & 15
                    out.append((8 + nib_ctx(mode, left, ab), x))
    return out

def layout(p):
    """stored tiles: full tiles at their CPS codes (sorted), then shrunk tiles at virtual codes vtop + slot, blocks sorted by (code, nx, ny), slots running. blank shrunk tiles keep their slot but store nothing.
    -> codes, tile bytes (None = blank), blocks [(block, mx, my, first slot)], vtop"""
    tiles = P.env()["tiles"]; sx, sy = p["scales"][0]
    top = (max(max(p["full"], default=0), max(P.env()["files"][p["ci"]]["tiles"], default=0)) + 16) & ~15
    assert all(v == 0 for v in p["bscale"].values())
    codes = sorted(p["full"]); tb = [bytes(np.asarray(tiles[c])) for c in codes]
    slot = 0; blocks = []
    for b in sorted(p["shrunk"]):
        mx, my, tl = p["shrunk"][b]; assert len(tl) == mx * my
        blocks.append((b, mx, my, slot)); slot += mx * my
        tb += tl
    codes = codes[:len(p["full"])] + [top + i for i in range(slot)]
    return codes, tb, blocks, top

def btab_bytes(blocks):
    out = bytearray(); prev = 0
    for (code, nx, ny), mx, my, slot in blocks:
        d = code - prev; assert d >= 0; prev = code
        out.append((nx - 1) << 4 | (ny - 1))
        if d < 255: out.append(d)
        else: out += bytes([255]) + d.to_bytes(3, "big")
    return bytes(out)

def build(fid, p, mode=None, dict_n=4096):
    codes, tb, blocks, vtop = layout(p)
    ntile = len(codes); nfull = len(p["full"])
    nz = [i for i, t in enumerate(tb) if t is not None]
    H = [codec.halves_of(tb[i]) for i in nz]; hd = codec.build_half_dict(codec.need_halves(H), dict_n); hidx = {v: i for i, v in enumerate(hd)}
    syms = {i: tile_syms(tb[i], hidx, mode) for i in nz}
    nctx = 8 if mode is None else 4 + PIXN[mode]; ctxmap = (lambda c: c) if mode is None else (lambda c: c if c < 8 else c - 4)
    fr = [[0] * 256 for _ in range(nctx)]
    for i in nz:
        for c, x in syms[i]: fr[ctxmap(c)][x] += 1
    cc = [canon(M.limited(fr[k], 10 if (mode is None or k < 4) else 12)) if sum(fr[k]) else ([0] * 16, [], {}) for k in range(nctx)]
    out = bytearray(); ent = {}
    for i, code in enumerate(codes):
        if i not in syms: continue
        cur = 0; nbits = 0; tl = bytearray()
        for c, x in syms[i]:
            r, l = cc[ctxmap(c)][2][x]; cur |= r << nbits; nbits += l
            while nbits >= 8: tl.append(cur & 255); cur >>= 8; nbits -= 8
        if nbits: tl.append(cur & 255)
        assert 0 < len(tl) < 256; ent[code] = (len(out), len(tl)); out += tl
    stream = bytes(out) + bytes(8)
    segs = M.segments(codes); idx = []
    for lo, n in segs: idx += [ent.get(c) for c in range(lo, lo + n)]
    nidx = len(idx); lens = bytes(0 if v is None else v[1] for v in idx)
    # group bases: stream byte offset of the first slot of each group of 16 slots = running sum of lengths
    grp = []; run = 0
    for k in range(0, nidx, GRP): grp.append(run); run += sum(lens[k:k + GRP])
    assert run == len(out)
    # offset check against ent
    for k, v in enumerate(idx):
        if v is not None: assert grp[k // GRP] + sum(lens[(k // GRP) * GRP:k]) == v[0]
    dict_b = b"".join(struct.pack(">I", v) for v in hd); assert len(hd) <= 16383
    tab = b"".join(struct.pack(">16H", *c[0]) + struct.pack(">256H", *(c[1] + [0] * (256 - len(c[1])))) for c in cc[:8 if mode is None else 4])
    if mode is not None:
        for k in range(4, nctx):
            ln = [0] * 16
            for sy, (r, l) in cc[k][2].items(): ln[sy] = l
            tab += bytes((ln[2 * j] << 4) | ln[2 * j + 1] for j in range(8))
    sct = b"".join(struct.pack(">HH", int(round(sx * 256)), int(round(sy * 256))) for sx, sy in p["scales"]) + bytes(16 - 4 * len(p["scales"]))
    bt = sct + btab_bytes(blocks)
    seg_off = 64 + len(dict_b); len_off = seg_off + 12 * len(segs); grp_off = (len_off + nidx + 3) // 4 * 4; tab_off = grp_off + 4 * len(grp); btab_off = tab_off + len(tab)
    head_len = btab_off + len(bt); bits_off = (head_len + SECT - 1) // SECT * SECT; file_bytes = (bits_off + len(stream) + SECT - 1) // SECT * SECT
    hb = bytearray(bits_off)
    struct.pack_into(">4s13I", hb, 0, b"MVT4" if mode is None else b"MVT5", fid, len(segs), nidx, 64 | ({None: 0, "left": 1, "la": 2}[mode] << 16), seg_off, len_off, grp_off, tab_off, bits_off, file_bytes, ntile, btab_off, len(blocks))
    struct.pack_into(">II", hb, 56, vtop, len(bt))
    hb[64:64 + len(dict_b)] = dict_b
    for i, (lo, n) in enumerate(segs): struct.pack_into(">III", hb, seg_off + 12 * i, lo, n, sum(x[1] for x in segs[:i]))
    hb[len_off:len_off + nidx] = lens
    for i, v in enumerate(grp): struct.pack_into(">I", hb, grp_off + 4 * i, v)
    hb[tab_off:tab_off + len(tab)] = tab; hb[btab_off:btab_off + len(bt)] = bt
    blob = bytes(hb) + stream; blob += bytes(file_bytes - len(blob))
    parts = dict(dict=len(dict_b), segs=12 * len(segs), index=nidx + 4 * len(grp), tables=len(tab), btab=len(bt), stream=len(out), head_pad=bits_off - head_len)
    return blob, dict(tiles=ntile, full=nfull, shrunk=ntile - nfull, blocks=len(blocks), file_bytes=file_bytes, pages=(file_bytes + 4095) // 4096, pages_f=file_bytes / 4096.0, nidx=nidx, blank=sum(1 for t in tb if t is None), parts=parts)

def read(blob):
    """reference reader: -> tile(code) -> 128 B | None (blank / absent), blocks list [(code, nx, ny, first slot)], scales, vtop"""
    (magic, fid, nseg, nidx, dict_off, seg_off, len_off, grp_off, tab_off, bits_off, fb, ntile, btab_off, nblk) = struct.unpack_from(">4s13I", blob, 0)
    vtop, btl = struct.unpack_from(">II", blob, 56); assert magic in (b"MVT4", b"MVT5")
    mode = {0: None, 1: "left", 2: "la"}[dict_off >> 16]; dict_off &= 0xffff; assert (magic == b"MVT4") == (mode is None)
    hd = list(struct.unpack_from(">%dI" % ((seg_off - dict_off) // 4), blob, dict_off))
    segs = [struct.unpack_from(">III", blob, seg_off + 12 * i) for i in range(nseg)]
    lens = blob[len_off:len_off + nidx]; grp = struct.unpack_from(">%dI" % ((nidx + GRP - 1) // GRP), blob, grp_off)
    nbyte = 8 if mode is None else 4
    tabs = [(struct.unpack_from(">16H", blob, tab_off + k * 544), struct.unpack_from(">256H", blob, tab_off + k * 544 + 32)) for k in range(nbyte)]
    if mode is not None:
        p0 = tab_off + 4 * 544
        for k in range(PIXN[mode]):
            ln = []
            for j in range(8): v = blob[p0 + 8 * k + j]; ln += [v >> 4, v & 15]
            cnt = [0] * 16; 
            for x in ln:
                if x: cnt[x] += 1
            sy = sorted((s_ for s_ in range(16) if ln[s_]), key=lambda s_: (ln[s_], s_)); tabs.append((cnt, sy))
    scales = [struct.unpack_from(">HH", blob, btab_off + 4 * i) for i in range(4)]
    blocks = []; pos = btab_off + 16; code = 0; slot = 0; sxy = scales[0]
    for _ in range(nblk):
        sh = blob[pos]; d = blob[pos + 1]; pos += 2
        if d == 255: d = int.from_bytes(blob[pos:pos + 3], "big"); pos += 3
        code += d; nx = (sh >> 4) + 1; ny = (sh & 15) + 1
        mx = (round(16 * nx * sxy[0] / 256) + 15) // 16; my = (round(16 * ny * sxy[1] / 256) + 15) // 16
        blocks.append((code, nx, ny, slot)); slot += mx * my
    assert pos - btab_off == btl
    stream = blob[bits_off:]
    def sym(k, bp):
        cnt, sy = tabs[k]; c = first = index = 0
        for l in range(1, 16):
            c |= (stream[bp >> 3] >> (bp & 7)) & 1; bp += 1; n = cnt[l]
            if c - n < first: return sy[index + (c - first)], bp
            index += n; first += n; first <<= 1; c <<= 1
        raise ValueError("bad code")
    def tile(code):
        for lo, n, k in segs:
            if lo <= code < lo + n:
                i = k + code - lo; ln = lens[i]
                if ln == 0: return None
                off = grp[i // GRP] + sum(lens[(i // GRP) * GRP:i]); bp = off * 8; hdr = []
                for j in range(8): s_, bp = sym(0 if j < 4 else 1, bp); hdr.append(s_)
                A, B = struct.unpack(">II", bytes(hdr)); h = []
                for q in range(32):
                    a = (A >> (31 - q)) & 1; bb = (B >> (31 - q)) & 1
                    if not a: v = h[q - 2] if bb else 0
                    elif not bb: x1, bp = sym(2, bp); x2, bp = sym(3, bp); v = hd[(x1 << 8 | x2) // 4]
                    elif mode is None:
                        v = 0
                        for kk in range(4): x, bp = sym(4 + kk, bp); v = v << 8 | x
                    else:
                        above = h[q - 2] if q >= 2 else 0; prev = h[q - 1] if (q & 1) else 0; v = 0
                        for kk in range(8):
                            left = (v & 15) if kk else (prev & 15); ab = (above >> (28 - 4 * kk)) & 15
                            x, bp = sym(4 + nib_ctx(mode, left, ab), bp); v = v << 4 | x
                    h.append(v)
                assert (bp + 7) // 8 - off == ln, "length byte disagrees with the decoded tile"
                return struct.pack(">32I", *h)
        return None
    return tile, blocks, scales, vtop

def check(blob, p):
    codes, tb, blocks, vtop = layout(p); tile, rb, scales, vt = read(blob); bad = 0
    assert vt == vtop
    for c, t in zip(codes, tb):
        g = tile(c)
        if (g is None) != (t is None) or (t is not None and g != t): bad += 1
    exp = [(b[0], b[1], b[2], s) for b, mx, my, s in blocks]
    if rb != exp: bad += 1
    return bad, len(codes), len(blocks)

def pages_of(parts): return sum(parts.values())

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--only", default=""); ap.add_argument("--check", action="store_true"); ap.add_argument("--extras", default="0.5"); ap.add_argument("--pix", default="none"); ap.add_argument("--dict", type=int, default=4096)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    ne = None if a.extras == "none" else (a.extras if a.extras == "all" else float(a.extras))
    L.setup(); P_ = L.plans(name_extras=ne); rows = {}
    for ci in L.ALL_CI:
        if a.only and str(ci) not in a.only.split(","): continue
        p = P_[ci]
        if not p["shrunk"] and not p["full"]: print("%-16s MX%02d: no tiles of its own (uses its base file), no file written" % (L.LABEL[ci], ci)); continue
        blob, r = build(ci, p, None if a.pix == "none" else a.pix, a.dict); fn = os.path.join(a.out, "MX%02d.BIN" % ci); open(fn, "wb").write(blob)
        msg = "%-16s MX%02d.BIN %8d B %3d pages (%.1f)  stored %6d (%d full, %d shrunk, %d blank)  blocks %5d" % (L.LABEL[ci], ci, r["file_bytes"], r["pages"], r["pages_f"], r["tiles"], r["full"], r["shrunk"], r["blank"], r["blocks"])
        if a.check:
            bad, nt, nb = check(blob, p); msg += "  CHECK %s (%d tiles, %d blocks)" % ("OK" if not bad else "FAIL %d" % bad, nt, nb); assert not bad
        print(msg, flush=True); r["label"] = L.LABEL[ci]; rows[ci] = r
    json.dump(rows, open(os.path.join(a.out, "build.json"), "w"), indent=1)
