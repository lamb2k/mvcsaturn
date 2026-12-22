#!/usr/bin/env python3
"""Per character art files for the disc (lane gfx 3): CHnn.BIN, nn = the character's region number in the codec lane's sets.json (order of its 'regions').
Each file holds EVERY tile of the character's graphics ROM region (hrd coded, saturn/codec/hrd_dec.S), not only the tiles a MAME run happened to draw, so a pose or move that no run
saw still has its art. The runtime (saturn/gfx/sat_gfx.c, chr_step) loads the files of the match's four picks into free cart pages when the picks are known.
Derived game data: outputs stay outside git.

file layout (big endian, whole 4 KB pages):
  head pages: 'MVCH', u32 lo, u32 hi (tile code range), u32 ncodes, u32 dict_off (64), u32 idx_off, u32 head_pages, u32 data_pages, u32 id, then zero to byte 64;
              the hrd dictionary (4096 u32 half rows, 16,384 bytes) at 64; the index (one u32 per code lo..hi) at idx_off; zero padding to a page
  data pages: hrd blobs, 2 byte aligned, never straddling a page
  index entry: 0xFFFFFFFF = blank tile, else (data page << 12) | offset in that page
usage: char_sets.py OUTDIR [--only NAME,...] [--report FILE]     env: CODEC_WORK (tiles.npy, sets.json of the codec lane)"""
import argparse, json, os, struct, sys
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--only", default="")
ap.add_argument("--report", default=None)
ap.add_argument("--obs", action="store_true", help="write COnn.BIN, the smaller file of the tiles that were seen drawn (the codec lane's observed sets plus --extra codes); the runtime falls back to it when the whole region does not fit")
ap.add_argument("--extra", default="", help="comma separated files of hex tile codes (first word of a line), added to the observed sets (art discovery loops)")
a = ap.parse_args()
W = os.environ["CODEC_WORK"]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "codec"))
import codec  # noqa: E402

tiles = np.load(W + "/tiles.npy", mmap_mode="r")
_sets = json.load(open(W + "/sets.json"))
regions = _sets["regions"]
extra = set()
for f in [x for x in a.extra.split(",") if x]:
    for l in open(f):
        if l.split():
            extra.add(int(l.split()[0], 16))
PAGE = 4096
os.makedirs(a.out, exist_ok=True)
rep = {}
for nn, (name, (lo, hi)) in enumerate(regions.items()):
    if a.only and name not in a.only.split(","):
        continue
    codes = list(range(lo, hi + 1))
    ts = [bytes(np.asarray(tiles[c])) for c in codes]
    if a.obs:
        seen = set(_sets["sets"][name + ":obs"]) | {c for c in extra if lo <= c <= hi}
        blank = [(not any(t)) or (c not in seen) for c, t in zip(codes, ts)]
    else:
        blank = [not any(t) for t in ts]
    solid = [t for t, b in zip(ts, blank) if not b]
    e = codec.encode_set(solid, "hrd", N=4096)
    assert all(d == t for d, t in zip(codec.decode_set(e, "hrd"), solid)), "round trip " + name
    # data pages
    pages, cur, ents, si = [], bytearray(), [], 0
    for b in blank:
        if b:
            ents.append(0xFFFFFFFF)
            continue
        blob = e["blobs"][si]; si += 1
        if len(cur) + len(blob) > PAGE:
            pages.append(bytes(cur) + bytes(PAGE - len(cur))); cur = bytearray()
        ents.append((len(pages) << 12) | len(cur))
        cur += blob
        if len(cur) & 1:
            cur += b"\0"
    if cur:
        pages.append(bytes(cur) + bytes(PAGE - len(cur)))
    dict_b = b"".join(struct.pack(">I", v) for v in e["hd"])
    dict_b += bytes(16384 - len(dict_b))
    idx_off = 64 + 16384
    idx_b = b"".join(struct.pack(">I", v) for v in ents)
    head = bytearray(idx_off + len(idx_b))
    head_pages = (len(head) + PAGE - 1) // PAGE
    struct.pack_into(">4sIIIIIIII", head, 0, b"MVCH", lo, hi, len(codes), 64, idx_off, head_pages, len(pages), nn)
    head[64:64 + 16384] = dict_b
    head[idx_off:] = idx_b
    head += bytes(head_pages * PAGE - len(head))
    fn = os.path.join(a.out, ("CO%02d.BIN" if a.obs else "CH%02d.BIN") % nn)
    open(fn, "wb").write(bytes(head) + b"".join(pages))
    rep[name] = dict(file=os.path.basename(fn), lo=lo, hi=hi, codes=len(codes), solid=len(solid), blank=len(codes) - len(solid), head_pages=head_pages, data_pages=len(pages),
                     bytes=(head_pages + len(pages)) * PAGE, raw=len(solid) * 128)
    print(name, rep[name], flush=True)
if a.report:
    json.dump(rep, open(a.report, "w"), indent=1)
