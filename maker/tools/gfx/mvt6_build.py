#!/usr/bin/env python3
"""fastcodec lane (2026-11-17): writer and reference reader of the MVT6 fighter art file (MXnn.BIN), the fast decoding successor of MVT5 la (docs/notes/RUNTIME.md section 47).
Same content as MVT5 la (full size, lossless, every tile at its CPS code), other coding:
  * per tile 16 row symbols (class of the left and right half row: zero, same as the half above, dictionary hit, raw), context = the previous row symbol (replaces the two 32 bit planes of MVT5),
  * dictionary hit: one symbol (index into a 256 entry dictionary),
  * raw half row: four byte pairs (two nibbles each), context = cluster of (class of the byte above, left nibble); K clusters, each its own Huffman code (MVT5 la: eight nibbles, 256 contexts),
  * all decode tables are stored ready to use in the file head (no table build at load): first level tables of W bits, longer codes through small second level tables.
Bits are packed least significant first. The tile index (one length byte per slot, one u32 group base per 16 slots, segments) is the one of art75_build.py.
Layout (big endian): 0 'MVT6' | 4 fid | 8 nseg | 12 nidx | 16 dict_off | 20 seg_off | 24 len_off | 28 grp_off | 32 tab_off | 36 bits_off | 40 file_bytes | 44 ntile | 48 nd | 52 K | 56 params | 60 tab_bytes
 64 row_off | 68 dict1_off | 72 pair_off | 76 aclass_off | 80 map_off | 84 l2idx_off (all relative to tab_off) | 88 lo | 92 hi (first code, one past the last)
params = W1 (pair first level bits) | WR << 8 | WD << 16.
Tables (tab_off): ROW 16 x (S 2^WR bytes, N 2^WR bytes) | DICT (S, N of 2^WD) | PAIR K blocks (S, N of 2^W1, then the block's second level pool) | dictionary pool | ACLASS 256 bytes (16 * class of the byte above - 128, signed; the entry for byte b is at b ^ 128, so that the table can be indexed by the sign extended byte) | MAP 256 u16 (byte offset of the cluster block by acl + left nibble) | l2idx.
S = symbol (row symbols times 4), N = 4 * (len - 1), or for a code longer than the window N = 0x80 | xb << 4 | offset >> 8 and S = offset & 255 (offset in u16 entries of the pool, entry = sym << 8 | N). Row tables have no second level.
usage: mvt6_build.py OUTDIR [--only ci,..] [--K 32] [--W1 5] [--lmax 8] [--check]   env as mixed_plan.py. Derived game data: outputs stay outside git."""
import os, sys, struct, argparse, json, collections, heapq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import numpy as np
import fit_mvt2 as M

SECT = 2048; GRP = 16; KA = 16

def canon(Ld):
    """code lengths {sym: len} -> {sym: (reversed code for lsb first emission, len)}, canonical by (len, sym)"""
    cnt = [0] * 17
    for l in Ld.values(): cnt[l] += 1
    sym = sorted(Ld, key=lambda s: (Ld[s], s)); code = 0; codes = {}; k = 0
    for l in range(1, 17):
        for _ in range(cnt[l]):
            s = sym[k]; k += 1; codes[s] = (int(format(code, "0%db" % l)[::-1], 2), l); code += 1
        code <<= 1
    return codes

def lengths(freq, lmax):
    if not sum(freq): return {}
    return M.limited(list(freq), lmax)

def kmeans(C, K, iters=15):
    """cluster the rows of the count matrix C (contexts x symbols) into K groups by code length; returns assignment per row"""
    nctx = C.shape[0]; tot_c = C.sum(1)
    if nctx <= K: return np.arange(nctx) % K
    P = (C + 0.01) / (C + 0.01).sum(1, keepdims=True)
    order = np.argsort(-tot_c); cent = [P[order[0]]]; d = np.full(nctx, 1e9)
    for _ in range(1, K):
        dd = (P * (np.log2(P) - np.log2(cent[-1]))).sum(1); d = np.minimum(d, dd); cent.append(P[np.argmax(d * np.sqrt(tot_c + 1))])
    cent = np.array(cent)
    for it in range(iters):
        a = (C @ (-np.log2(cent)).T).argmin(1)
        Mx = np.zeros((K, C.shape[1])); np.add.at(Mx, a, C); cent = (Mx + 0.02) / (Mx + 0.02).sum(1, keepdims=True)
    return a

def halves_arr(tiles):
    return np.array([np.frombuffer(t, dtype=">u4") for t in tiles], dtype=np.uint32)

def classify(H, dictN):
    n = len(H)
    zero = (H == 0); same = np.zeros_like(zero); same[:, 2:] = (H[:, 2:] == H[:, :-2]) & ~zero[:, 2:]
    need = ~zero & ~same
    cnt = collections.Counter(H[need].tolist())
    top = [v for v, c in cnt.most_common(dictN) if c >= 3]
    idx = {v: i for i, v in enumerate(top)}
    isd = np.isin(H, top) & need if top else np.zeros_like(need); raw = need & ~isd
    cls = np.where(zero, 0, np.where(same, 1, np.where(isd, 2, 3)))
    return cls, top, idx

def pair_ctx_features(H, cls):
    """for every raw half: (tile, q) and per pair j: above byte, left nibble, symbol"""
    ti, qi = np.nonzero(cls == 3)
    h = H[ti, qi]; ab = np.where(qi >= 2, H[ti, np.maximum(qi - 2, 0)], 0); pv = np.where((qi & 1) == 1, H[ti, np.maximum(qi - 1, 0)], 0)
    by = np.stack([(h >> (24 - 8 * j)) & 255 for j in range(4)], 1).astype(np.int64)
    aby = np.stack([(ab >> (24 - 8 * j)) & 255 for j in range(4)], 1).astype(np.int64)
    left = np.zeros((len(h), 4), np.int64); left[:, 0] = (pv & 15)
    for j in range(1, 4): left[:, j] = by[:, j - 1] & 15
    return ti, qi, by, aby, left

def build_tables(syms_by_ctx, lmax, W, symscale=1):
    """syms_by_ctx: list over contexts of freq lists. -> per context (lengths, codes, S bytes (2^W), N bytes (2^W), L2 list of u16 (sym << 8 | N))
    S = symbol * symscale (low byte), N = 4 * (len - 1); a code longer than W: N = 0x80 | xb << 4 | offset >> 8, S = offset & 255, offset in u16 entries of the second level pool"""
    res = []
    for fr in syms_by_ctx:
        Ld = lengths(fr, lmax); codes = canon(Ld) if Ld else {}
        S = [0] * (1 << W); N = [0] * (1 << W); L2 = []
        groups = collections.defaultdict(list)
        for s, (r, l) in codes.items():
            if l <= W:
                for x in range(r, 1 << W, 1 << l): S[x] = (s * symscale) & 255; N[x] = 4 * (l - 1)
            else: groups[r & ((1 << W) - 1)].append((s, r, l))
        for pre, lst in sorted(groups.items()):
            mx = max(l for s, r, l in lst); xb = mx - W; assert xb <= 7
            off = len(L2); L2 += [0] * (1 << xb)
            for s, r, l in lst:
                rr = r >> W
                for x in range(rr, 1 << xb, 1 << (l - W)): L2[off + x] = (((s * symscale) & 255) << 8) | (4 * (l - 1))
            assert off < 4096
            S[pre] = off & 255; N[pre] = 0x80 | (xb << 4) | (off >> 8)
        res.append((Ld, codes, S, N, L2))
    return res

def encode_file(tiles, params):
    K = params["K"]; W1 = params["W1"]; WR = params.get("WR", 5); WD = params.get("WD", 6); lmax = params["lmax"]; dictN = params.get("dictN", 256)
    nzi = [i for i, t in enumerate(tiles) if t is not None]
    H = halves_arr([tiles[i] for i in nzi]); n = len(H)
    cls, top, idx = classify(H, dictN)
    # row symbols
    cls = cls.copy(); cls[:, 0:2] = np.where(cls[:, 0:2] == 1, 0, cls[:, 0:2])   # same as the half above on the first row = zero
    rs = cls[:, 0::2] * 4 + cls[:, 1::2]
    prev = np.concatenate([np.zeros((n, 1), np.int64), rs[:, :-1]], 1)
    frR = np.zeros((16, 16), np.int64); np.add.at(frR, (prev.reshape(-1), rs.reshape(-1)), 1)
    # dictionary index frequency
    frD = [0] * 256
    for v in H[cls == 2]: frD[idx[int(v)]] += 1
    # pair contexts
    ti, qi, by, aby, left = pair_ctx_features(H, cls)
    # stage 1: classes of the byte above
    C1 = np.zeros((256, 256)); 
    np.add.at(C1, (aby.reshape(-1), by.reshape(-1)), 1)
    acl = kmeans(C1, KA); acl = np.array(acl)
    # stage 2: contexts aclass*16+l -> K clusters
    ctx = acl[aby] * 16 + left
    C2 = np.zeros((KA * 16, 256)); np.add.at(C2, (ctx.reshape(-1), by.reshape(-1)), 1)
    mp = kmeans(C2, K); mp = np.array(mp)
    cl = mp[ctx]                                        # cluster per pair
    frP = np.zeros((K, 256), np.int64); np.add.at(frP, (cl.reshape(-1), by.reshape(-1)), 1)
    tR = build_tables([[int(x) for x in frR[c]] for c in range(16)], params.get('lmaxR', WR), WR, 4)
    assert all(not t[4] for t in tR), 'row tables must not need a second level'
    tD = build_tables([frD], lmax, WD)
    tP = build_tables([[int(x) for x in frP[c]] for c in range(K)], lmax, W1)
    # per tile symbol streams in order; emit bits
    cR = {c: tR[c][1] for c in range(16)}; cD = tD[0][1]; cP = {c: tP[c][1] for c in range(K)}
    stream = bytearray(); ent = {}
    # index of raw half records per tile
    rawpos = collections.defaultdict(list)
    for k, (t_, q_) in enumerate(zip(ti.tolist(), qi.tolist())): rawpos[(t_, q_)] = k
    cl_l = cl.tolist(); by_l = by.tolist()
    nsym = collections.Counter(); bitsc = collections.Counter()
    for t_ in range(n):
        cur = 0; nb = 0; tl = bytearray(); p = 0
        def put(code, l):
            nonlocal cur, nb
            cur |= code << nb; nb += l
            while nb >= 8: tl.append(cur & 255); cur >>= 8; nb -= 8
        for r in range(16):
            R = int(rs[t_, r]); c, l = cR[p][R]; put(c, l); p = R; nsym["row"] += 1; bitsc["row"] += l
            for q in (2 * r, 2 * r + 1):
                c_ = cls[t_, q]
                if c_ == 2: c, l = cD[idx[int(H[t_, q])]]; put(c, l); nsym["dict"] += 1; bitsc["dict"] += l
                elif c_ == 3:
                    k = rawpos[(t_, q)]
                    for j in range(4): c, l = cP[cl_l[k][j]][by_l[k][j]]; put(c, l); nsym["pair"] += 1; bitsc["pair"] += l
        if nb: tl.append(cur & 255)
        assert 0 < len(tl) < 256, len(tl)
        ent[nzi[t_]] = (len(stream), len(tl)); stream += tl
    st = dict(tiles=n, stream=len(stream), nsym={k: v / n for k, v in nsym.items()}, bytes_pt={k: v / 8 / n for k, v in bitsc.items()}, dict_n=len(top),
              tabR=sum(len(t[3]) for t in tR), tabD=len(tD[0][3]), tabP=sum(len(t[3]) for t in tP))
    return dict(stream=bytes(stream) + bytes(8), ent=ent, top=top, acl=acl, mp=mp, tR=tR, tD=tD, tP=tP, K=K, W1=W1, WR=WR, WD=WD, st=st)

def serialize(fid, codes, tiles, E):
    K = E["K"]; W1 = E["W1"]; WR = E["WR"]; WD = E["WD"]
    segs = M.segments(codes); code_i = {c: i for i, c in enumerate(codes)}; idx = []
    for lo, n in segs: idx += [E["ent"].get(code_i[c]) if c in code_i else None for c in range(lo, lo + n)]
    nidx = len(idx); lens = bytes(0 if v is None else v[1] for v in idx)
    grp = []; run = 0
    for k in range(0, nidx, GRP): grp.append(run); run += sum(lens[k:k + GRP])
    assert run == len(E["stream"]) - 8
    tb = bytearray(); offs = {}
    offs["row"] = 0
    for c in range(16): tb += bytes(E["tR"][c][2]) + bytes(E["tR"][c][3])
    offs["dict"] = len(tb); tb += bytes(E["tD"][0][2]) + bytes(E["tD"][0][3])
    offs["pair"] = len(tb); blk = []
    for c in range(K):
        blk.append(len(tb) - offs["pair"]); t = E["tP"][c]
        tb += bytes(t[2]) + bytes(t[3]) + struct.pack(">%dH" % len(t[4]), *t[4])
    assert blk[-1] < 65536
    dpool = len(tb); tb += struct.pack(">%dH" % len(E["tD"][0][4]), *E["tD"][0][4])
    while len(tb) & 3: tb += b"\0"
    offs["aclass"] = len(tb); tb += bytes((int(E["acl"][(k + 128) & 255]) * 16 - 128) & 255 for k in range(256))       # 16 * class - 128 (a signed byte), the map is indexed by that + 128 + left nibble
    offs["map"] = len(tb)
    for k in range(256): tb += struct.pack(">H", blk[int(E["mp"][k])])      # map[acl * 16 + l] = byte offset of the cluster block
    offs["l2idx"] = len(tb)
    for p in [0] * 16 + [dpool]: tb += struct.pack(">I", p)                 # second level pools of the 16 row tables (none) and the dictionary table
    dict_b = b"".join(struct.pack(">I", v) for v in E["top"])
    dict_off = 96; seg_off = dict_off + len(dict_b); len_off = seg_off + 12 * len(segs); grp_off = (len_off + nidx + 3) // 4 * 4; tab_off = (grp_off + 4 * len(grp) + 15) // 16 * 16
    head_len = tab_off + len(tb); bits_off = (head_len + SECT - 1) // SECT * SECT; file_bytes = (bits_off + len(E["stream"]) + SECT - 1) // SECT * SECT
    hb = bytearray(bits_off)
    struct.pack_into(">4s12I", hb, 0, b"MVT6", fid, len(segs), nidx, dict_off, seg_off, len_off, grp_off, tab_off, bits_off, file_bytes, len(codes), len(E["top"]))
    struct.pack_into(">III", hb, 52, K, W1 | (WR << 8) | (WD << 16), len(tb))
    struct.pack_into(">6I", hb, 64, offs["row"], offs["dict"], offs["pair"], offs["aclass"], offs["map"], offs["l2idx"])
    struct.pack_into(">II", hb, 88, segs[0][0], segs[-1][0] + segs[-1][1])
    hb[dict_off:dict_off + len(dict_b)] = dict_b
    for i, (lo, n) in enumerate(segs): struct.pack_into(">III", hb, seg_off + 12 * i, lo, n, sum(x[1] for x in segs[:i]))
    hb[len_off:len_off + nidx] = lens
    for i, v in enumerate(grp): struct.pack_into(">I", hb, grp_off + 4 * i, v)
    hb[tab_off:tab_off + len(tb)] = tb
    blob = bytes(hb) + E["stream"]; blob += bytes(file_bytes - len(blob))
    parts = dict(dict=len(dict_b), segs=12 * len(segs), index=nidx + 4 * len(grp), tables=len(tb), stream=len(E["stream"]) - 8, head_pad=bits_off - head_len)
    info = dict(file_bytes=file_bytes, pages=(file_bytes + 4095) // 4096, pages_f=file_bytes / 4096.0, parts=parts, nidx=nidx, offs=offs, **E["st"])
    return blob, info

def read(blob):
    """reference reader: -> tile(code) -> 128 B | None (blank / absent). Uses the stored decode tables only (first and second level), not the code lengths."""
    (magic, fid, nseg, nidx, dict_off, seg_off, len_off, grp_off, tab_off, bits_off, fb, ntile, nd, K, params, tab_bytes) = struct.unpack_from(">4s15I", blob, 0)
    assert magic == b"MVT6" and (params >> 24) == 0, "not a layout 0 file (a layout 1 file is read by mvt6_vlc2.read1)"
    row_o, dict_o, pair_o, acl_o, map_o, l2i_o = struct.unpack_from(">6I", blob, 64)
    W1 = params & 255; WR = (params >> 8) & 255; WD = (params >> 16) & 255
    hd = list(struct.unpack_from(">%dI" % nd, blob, dict_off))
    segs = [struct.unpack_from(">III", blob, seg_off + 12 * i) for i in range(nseg)]
    lens = blob[len_off:len_off + nidx]; grp = struct.unpack_from(">%dI" % ((nidx + GRP - 1) // GRP), blob, grp_off)
    T = blob[tab_off:tab_off + tab_bytes]
    def u16(o): return (T[o] << 8) | T[o + 1]
    ACL = [0] * 256
    for k in range(256): ACL[(k + 128) & 255] = ((T[acl_o + k] ^ 128) - 128) + 128
    MAP = [u16(map_o + 2 * i) for i in range(256)]
    dpool = struct.unpack_from(">I", T, l2i_o + 4 * 16)[0]
    stream = blob[bits_off:]
    def bits(bp, n):
        x = 0
        for i in range(n): x |= ((stream[(bp + i) >> 3] >> ((bp + i) & 7)) & 1) << i
        return x
    def decode(base, W, pool, bp):
        S = T[base + bits(bp, W)]; N = T[base + (1 << W) + bits(bp, W)]
        if N & 0x80:
            xb = (N >> 4) & 7; off = S + ((N & 15) << 8)
            e = u16(pool + 2 * (off + bits(bp + W, xb))); S = e >> 8; N = e & 255
        return S, bp + (N // 4 + 1)
    def tile(code):
        for lo, n, k in segs:
            if lo <= code < lo + n:
                i = k + code - lo; ln = lens[i]
                if ln <= 1: return None      # 0 blank, 1 absent (bridging filler, fit2)
                off = grp[i // GRP] + sum(lens[(i // GRP) * GRP:i]); bp = off * 8; h = []; p = 0
                for r in range(16):
                    S, bp = decode(row_o + p * (2 << WR), WR, 0, bp); R = S >> 2; p = R
                    for side in (0, 1):
                        c_ = (R >> (2 - 2 * side)) & 3; q = 2 * r + side
                        if c_ == 0: h.append(0)
                        elif c_ == 1: h.append(h[q - 2])
                        elif c_ == 2: s, bp = decode(dict_o, WD, dpool, bp); h.append(hd[s])
                        else:
                            ab = h[q - 2] if q >= 2 else 0; lv = (h[q - 1] & 15) if side else 0; v = 0
                            for j in range(4):
                                abyte = (ab >> (24 - 8 * j)) & 255; blk = pair_o + MAP[ACL[abyte] + lv]
                                s, bp = decode(blk, W1, blk + (2 << W1), bp)
                                v = (v << 8) | s; lv = s & 15
                            h.append(v)
                assert (bp + 7) // 8 - off == ln, "length byte disagrees with the decoded tile"
                return struct.pack(">32I", *h)
        return None
    return tile

def check(blob, tiles, codes):
    tile = read(blob); bad = 0
    for c, t in zip(codes, tiles):
        g = tile(c)
        if (g is None) != (t is None) or (t is not None and g != t): bad += 1
    return bad

def load_plan(ci):
    import mixed_plan as P, art75_build as B
    p = P.plan(ci, dict(P.RULES["tiers"]["T0_full"])); codes, tb, blocks, vtop = B.layout(p)
    return codes, [None if t is None else bytes(t) for t in tb]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--only", default=""); ap.add_argument("--check", action="store_true")
    ap.add_argument("--K", type=int, default=32); ap.add_argument("--W1", type=int, default=5); ap.add_argument("--lmax", type=int, default=8); ap.add_argument("--WR", type=int, default=5); ap.add_argument("--WD", type=int, default=6)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); rows = {}
    for ci in [int(x) for x in a.only.split(",")] if a.only else [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16]:
        codes, tiles = load_plan(ci)
        E = encode_file(tiles, dict(K=a.K, W1=a.W1, lmax=a.lmax, WR=a.WR, WD=a.WD))
        blob, info = serialize(ci, codes, tiles, E)
        open(os.path.join(a.out, "MX%02d.BIN" % ci), "wb").write(blob + bytes(-len(blob) % 4096))   # whole 4 KB pages, as the loader reads them (header file_bytes keeps the unpadded size)
        msg = "MX%02d %7d B %3d pages (%.1f) tiles %d stream %.2f B/tile tables %d B syms/tile row %.1f dict %.1f pair %.1f" % (ci, info["file_bytes"], info["pages"], info["pages_f"], info["tiles"], info["parts"]["stream"] / info["tiles"], info["parts"]["tables"], info["nsym"]["row"], info["nsym"]["dict"], info["nsym"]["pair"]) + " | B/tile row %.2f dict %.2f pair %.2f" % (info["bytes_pt"]["row"], info["bytes_pt"]["dict"], info["bytes_pt"]["pair"])
        if a.check: bad = check(blob, tiles, codes); msg += "  CHECK %s" % ("OK" if not bad else "FAIL %d" % bad); assert not bad
        print(msg, flush=True); rows[ci] = info
    json.dump(rows, open(os.path.join(a.out, "build.json"), "w"), indent=1, default=int)
