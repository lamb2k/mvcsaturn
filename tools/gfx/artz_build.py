#!/usr/bin/env python3
"""artz lane (2026-11-16): per character art files v2 (CZnn.BIN): the static-walk tile set, hrd coded, sparse index, every 4 KB data page raw-deflated.
Format note: docs/notes/ARTZ.md section 3. Decoder: saturn/codec/artz_inflate.[ch] (new files), page cache API saturn/codec/artz_pages.[ch].
Sets (docs/notes/ARTZ.md section 1): selectable character = every non-blank tile of its region (as char_sets.py) UNION every non-blank tile that the static walk
(tools/gfx/artwalk.py, tools/gfx/artz_cover.py) reaches from its character index, wherever the code lies. Hidden and alternate indices get a file of their own (alternates:
only the tiles their selectable base file lacks; --standalone makes them whole). --lean leaves out walk tiles that the resident common art or another character's region
already hold (smaller, but the file no longer holds every tile the walk reaches).
usage: artz_build.py OUTDIR [--report FILE] [--only NAME,..] [--lean] [--level9only] [--dump-raw DIR]    env: AW_PROG AW_TILES AW_SETS CODEC_WORK AW_ARTCENSUS
Derived game data: outputs stay outside git."""
import argparse, json, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import numpy as np
import codec  # noqa: E402

PAGE = 4096; SECT = 2048; DICT = 16384
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--report"); ap.add_argument("--only", default="")
ap.add_argument("--lean", action="store_true"); ap.add_argument("--standalone", action="store_true")
ap.add_argument("--level9only", action="store_true", help="do not try the other deflate strategies per page")
ap.add_argument("--dump-raw", default=None, help="write CZnn.raw (the raw pages, 4 KB each) beside the test harness input")
a = ap.parse_args()
import artz_sets as S
G = S.load_all(); tiles = G["tiles"]; regs = G["regs"]
os.makedirs(a.out, exist_ok=True)

def deflate_best(p):
    best = None
    tries = [(9, zlib.Z_DEFAULT_STRATEGY)] + ([] if a.level9only else [(9, zlib.Z_FILTERED), (6, zlib.Z_DEFAULT_STRATEGY), (1, zlib.Z_DEFAULT_STRATEGY)])
    for lv, st in tries:
        c = zlib.compressobj(lv, zlib.DEFLATED, -15, 9, st); r = c.compress(p) + c.flush()
        if best is None or len(r) < len(best): best = r
    return best

def segments(codes):
    """runs of the sorted code list; runs closer than 4 codes merge (an index entry is 4 bytes, a segment record 12)"""
    segs = []
    for c in codes:
        if segs and c - (segs[-1][0] + segs[-1][1]) < 4: segs[-1][1] = c - segs[-1][0] + 1
        else: segs.append([c, 1])
    return segs

def build(fid, label, tset):
    codes = sorted(tset)
    ts = [bytes(np.asarray(tiles[c])) for c in codes]
    e = codec.encode_set(ts, "hrd", N=4096)
    assert all(d == t for d, t in zip(codec.decode_set(e, "hrd"), ts)), "round trip " + label
    pages, cur = [], bytearray(); ent = {}
    for c, blob in zip(codes, e["blobs"]):
        if len(cur) + len(blob) > PAGE: pages.append(bytes(cur) + bytes(PAGE - len(cur))); cur = bytearray()
        ent[c] = (len(pages) << 12) | len(cur); cur += blob
        if len(cur) & 1: cur += b"\0"
    if cur: pages.append(bytes(cur) + bytes(PAGE - len(cur)))
    segs = segments(codes)
    idx = []
    for lo, n in segs: idx += [ent.get(c, 0xFFFFFFFF) for c in range(lo, lo + n)]
    comp = []; pdir = []; pos = 0
    for p in pages:
        r = deflate_best(p); stored = len(r) >= PAGE
        if stored: r = p
        if pos & 1: comp.append(b"\0"); pos += 1
        pdir.append(pos | (0x80000000 if stored else 0)); comp.append(r); pos += len(r)
    pdir.append(pos)
    data = b"".join(comp) + bytes(8)
    dict_b = b"".join(struct.pack(">I", v) for v in e["hd"]); dict_b += bytes(DICT - len(dict_b))
    seg_off = 64 + DICT; pdir_off = seg_off + 12 * len(segs); idx_off = pdir_off + 4 * len(pdir)
    head_len = idx_off + 4 * len(idx); data_off = (head_len + SECT - 1) // SECT * SECT
    hb = bytearray(data_off)
    file_bytes = (data_off + len(data) + SECT - 1) // SECT * SECT
    struct.pack_into(">4sIIIIIIIIIIII", hb, 0, b"MVZ2", fid, len(segs), len(idx), len(pages), 64, seg_off, pdir_off, idx_off, data_off, file_bytes, len(pages) * PAGE, 1)
    hb[64:64 + DICT] = dict_b
    k = 0
    for i, (lo, n) in enumerate(segs):
        struct.pack_into(">III", hb, seg_off + 12 * i, lo, n, k); k += n
    for i, v in enumerate(pdir): struct.pack_into(">I", hb, pdir_off + 4 * i, v)
    for i, v in enumerate(idx): struct.pack_into(">I", hb, idx_off + 4 * i, v)
    blob = bytes(hb) + data; blob += bytes(file_bytes - len(blob))
    fn = os.path.join(a.out, "CZ%02d.BIN" % fid); open(fn, "wb").write(blob)
    if a.dump_raw:
        os.makedirs(a.dump_raw, exist_ok=True); open(os.path.join(a.dump_raw, "CZ%02d.raw" % fid), "wb").write(b"".join(pages))
    raw_head = idx_off + 4 * len(idx) - 4 * len(pdir) - 12 * len(segs) + 12 * len(segs)   # head without the page directory (a raw file has none)
    return dict(file="CZ%02d.BIN" % fid, label=label, tiles=len(codes), segs=len(segs), data_pages=len(pages), raw_data_bytes=len(pages) * PAGE, comp_data_bytes=pos,
                ratio=round(pos / (len(pages) * PAGE), 4), head_bytes=head_len, file_bytes=file_bytes, cart_pages=file_bytes // PAGE if file_bytes % PAGE == 0 else file_bytes // PAGE + 1,
                raw_equiv_kb=round((head_len - 4 * len(pdir) + len(pages) * PAGE) / 1024, 1), kb=round(file_bytes / 1024, 1), stored_pages=sum(1 for v in pdir[:-1] if v >> 31))

def old_ch(name):
    """the char_sets.py CH file of the region (dense index lo..hi, whole 4 KB pages), size in KB, rebuilt with the same encoder"""
    lo, hi = regs[name]; ts = sorted(S.region_set(G, name))
    e = codec.encode_set([bytes(np.asarray(tiles[c])) for c in ts], "hrd", N=4096)
    pages, cur = 0, 0
    for b in e["blobs"]:
        if cur + len(b) > PAGE: pages += 1; cur = 0
        cur += len(b) + (len(b) & 1)
    if cur: pages += 1
    head = (64 + DICT + 4 * (hi - lo + 1) + PAGE - 1) // PAGE
    return (head + pages) * 4

rep = {}
only = [x for x in a.only.split(",") if x]
for f in S.file_sets(G, a.lean, a.standalone):
    if only and f["label"] not in only: continue
    if not f["tiles"]:
        rep[f["label"]] = dict(label=f["label"], ci=f["ci"], tiles=0, walk_tiles=len(f["walk"]), base_ci=f["base_ci"], kb=0, note="no tile beyond its base file"); print(f["label"], "no delta"); continue
    r = build(f["fid"], f["label"], f["tiles"]); r.update(ci=f["ci"], walk_tiles=len(f["walk"]), base_ci=f["base_ci"])
    if f["kind"] == "select":
        r.update(region_tiles=len(f["region"]), walk_outside_own_region=len(f["extra"]), of_them_resident=f["extra_resident"], of_them_other_region=f["extra_other_region"],
                 walk_missing_in_file=len(f["walk"] - f["tiles"]), old_ch_kb=old_ch(f["label"]))
    rep[f["label"]] = r
    print(f["label"], {k: r[k] for k in ("tiles", "segs", "data_pages", "ratio", "kb", "raw_equiv_kb")}, flush=True)
if a.report: json.dump(rep, open(a.report, "w"), indent=1)
