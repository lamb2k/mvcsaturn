#!/usr/bin/env python3
"""fit lane (2026-11-16): MVT2 file size of any list of tiles, without writing the file. The sizing follows tools/gfx/artz_thuff.py exactly (hrd blobs with a dictionary of 4,096 half rows,
8 static Huffman code sets with the structure contexts, codes limited to 10 bits, 16 KB dictionary, sparse index of 4 B a code slot, 8 x 544 B tables, 2,048 byte sectors).
mvt2_size(codes, tile_bytes) -> dict(tiles, blob_bytes, stream_bytes, head_bytes, file_bytes, pages)   codes = sorted tile codes (index slots), tile_bytes = list of 128 B tiles in code order.
The size is a HOST measurement of the real encoder; it is not an estimate by ratio. Needs CODEC_WORK in the environment (tools/codec/codec.py)."""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import codec

SECT = 2048; NC = 8

def limited(freq, maxlen):
    sy = sorted((x, i) for i, x in enumerate(freq) if x > 0)
    if len(sy) == 1: return {sy[0][1]: 1}
    leaves = [(w, [i]) for w, i in sy]; prev = leaves
    for _ in range(maxlen - 1):
        pk = [(prev[k][0] + prev[k + 1][0], prev[k][1] + prev[k + 1][1]) for k in range(0, len(prev) - 1, 2)]
        prev = sorted(leaves + pk, key=lambda t: t[0])
    L = {}
    for w, ss in prev[:2 * len(sy) - 2]:
        for i in ss: L[i] = L.get(i, 0) + 1
    return L

def ctxs(b):
    A, B = struct.unpack(">II", b[:8]); c = [0, 0, 0, 0, 1, 1, 1, 1]
    for h in range(32):
        if (A >> (31 - h)) & 1: c += [4, 5, 6, 7] if (B >> (31 - h)) & 1 else [2, 3]
    assert len(c) == len(b)
    return c

def segments(codes):
    segs = []
    for c in codes:
        if segs and c - (segs[-1][0] + segs[-1][1]) < 4: segs[-1][1] = c - segs[-1][0] + 1
        else: segs.append([c, 1])
    return segs

def mvt2_size(codes, tile_bytes, maxlen=10):
    if not codes: return dict(tiles=0, blob_bytes=0, stream_bytes=0, head_bytes=0, file_bytes=0, pages=0)
    e = codec.encode_set(list(tile_bytes), "hrd", N=4096); blobs = e["blobs"]
    cx = [ctxs(b) for b in blobs]; fr = [[0] * 256 for _ in range(NC)]
    for b, c in zip(blobs, cx):
        for x, k in zip(b, c): fr[k][x] += 1
    bits = 0
    for k in range(NC):
        if sum(fr[k]):
            L = limited(fr[k], maxlen)
            bits += sum(fr[k][s] * l for s, l in L.items())
    stream = (bits + 7) // 8 + 8
    segs = segments(codes); nidx = sum(n for _, n in segs)
    head = 64 + 16384 + 12 * len(segs) + 4 * nidx + NC * (32 + 512)
    bits_off = (head + SECT - 1) // SECT * SECT
    fb = (bits_off + stream + SECT - 1) // SECT * SECT
    return dict(tiles=len(codes), blob_bytes=sum(len(b) for b in blobs), stream_bytes=(bits + 7) // 8, head_bytes=head, file_bytes=fb, pages=(fb + 4095) // 4096)

def mvt2_tilebits(codes, tile_bytes, maxlen=10):
    """stream bits of each tile in the same encode (code lengths of the whole set): additive attribution of the stream part of the file to tile classes"""
    e = codec.encode_set(list(tile_bytes), "hrd", N=4096); blobs = e["blobs"]
    cx = [ctxs(b) for b in blobs]; fr = [[0] * 256 for _ in range(NC)]
    for b, c in zip(blobs, cx):
        for x, k in zip(b, c): fr[k][x] += 1
    L = [limited(fr[k], maxlen) if sum(fr[k]) else {} for k in range(NC)]
    return [sum(L[k][x] for x, k in zip(b, c)) for b, c in zip(blobs, cx)]
