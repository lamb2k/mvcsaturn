#!/usr/bin/env python3
"""artz lane: reader of the v2 character art file (CZnn.BIN, docs/notes/ARTZ.md section 3). Pure Python reference of the loader's parse:
parse(bytes) -> dict(head fields, segs, pdir, idx); page(blob, h, n) -> the 4 KB raw page n; tile_page(h, code) -> (page, offset) or None."""
import struct, zlib

def parse(b):
    (magic, fid, nseg, ncodes, npages, dict_off, seg_off, pdir_off, idx_off, data_off, file_bytes, raw_bytes, flags) = struct.unpack(">4sIIIIIIIIIIII", b[:52])
    assert magic == b"MVZ2"
    segs = [struct.unpack_from(">III", b, seg_off + 12 * i) for i in range(nseg)]
    pdir = list(struct.unpack_from(">%dI" % (npages + 1), b, pdir_off))
    idx = list(struct.unpack_from(">%dI" % ncodes, b, idx_off))
    return dict(id=fid, nseg=nseg, ncodes=ncodes, npages=npages, dict_off=dict_off, data_off=data_off, file_bytes=file_bytes, segs=segs, pdir=pdir, idx=idx)

def page(b, h, n):
    s = h["pdir"][n]; e = h["pdir"][n + 1] & 0x7fffffff; st = s >> 31; s &= 0x7fffffff
    raw = b[h["data_off"] + s:h["data_off"] + e]
    return raw if st else zlib.decompress(raw, -15)

def tile_page(h, code):
    for lo, n, k in h["segs"]:
        if lo <= code < lo + n:
            v = h["idx"][k + code - lo]
            return None if v == 0xFFFFFFFF else (v >> 12, v & 0xfff)
    return None

def codes(h):
    return {lo + i for lo, n, k in h["segs"] for i in range(n) if h["idx"][k + i] != 0xFFFFFFFF}
