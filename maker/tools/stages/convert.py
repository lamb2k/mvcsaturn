#!/usr/bin/env python3
"""Stage converter: CPS2 scroll layers -> VDP2 NBG data, one pack file per stage (format MVSP v1, docs/notes/STAGES.md).

usage: convert.py [stage ...] [--out DIR]      (default: all 12 stages, DIR = $STG_WORK/packs)
Reads capture.sh evidence under $STG_WORK/runs/st_N (gfxram dumps + registers) and the graphics region dump. Writes
packN.mvsp and packN.json (report) next to each other. Nothing here is committed: packs are derived game data.

Plan (see docs/notes/STAGES.md for the reasoning and what cannot map exactly):
  scroll1 8x8   -> NBG0, 8x8 character mode, one 64x64 page, the four planes all point at that page (512 px wrap)
  scroll2 16x16 -> NBG1, 16x16 character mode, plane = 1 page (32x32 characters), 2x2 planes = 1024x1024 px
  scroll3 32x32 -> NBG2, 16x16 character mode (a CPS2 tile = 2x2 characters), plane = 2x2 pages, 2x2 planes = 2048x2048 px
  all 16 colours, 2 word pattern names (7 bit palette number, H/V flip, 15 bit character number), CRAM mode 1, VRAM split
  into four 128 KB banks (A0 maps, A1/B0/B1 characters).  Pens map p -> p+1, 15 -> 0 (transparent), as kit/tools/cps2_tiles.py.
Dedupe: whole characters, folded under H/V/HV flip, per layer. The runtime keeps translating the live CPS2 map RAM with the
code tables in the pack, so animated map cells and map page swaps work as long as the tile code was seen in the capture.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2layers as C

MAGIC = 0x4D565350  # 'MVSP'
VERSION = 1
LAYER_NBG = (0, 1, 2)
CHAR_PX = (8, 16, 16)            # VDP2 character size per layer
CHAR_BYTES = (32, 128, 128)
BANK = 0x20000                    # 128 KB
CRAM_SCROLL_BANKS = 96            # banks 0..95 for scroll, 96..127 left for VDP1 sprite palettes (ASSUMED split)
UNSEEN = 0xFFFF                   # dense table filler: tile code not seen in the capture


def norm(p):
    return p.replace(chr(92), "/")


# ---------- pixel helpers ----------

def flip_variants(a: np.ndarray):
    """index f = bit0 horizontal, bit1 vertical."""
    return [a, a[:, ::-1], a[::-1, :], a[::-1, ::-1]]


def canon(pens: np.ndarray):
    """-> (key bytes, flip f such that pens == flip_f(canonical))"""
    best = None
    for f, v in enumerate(flip_variants(pens)):
        b = np.ascontiguousarray(v).tobytes()
        if best is None or b < best[0]:
            best = (b, f)
    return best


def saturn_cells(pens: np.ndarray) -> bytes:
    """pens (8,8) or (16,16) uint8 with 15 transparent -> VDP2 4bpp cell bytes. 16x16 = TL, TR, BL, BR cells."""
    p = ((pens.astype(np.int32) + 1) & 15).astype(np.uint8)

    def cell(a):
        return ((a[:, 0::2] << 4) | a[:, 1::2]).astype(np.uint8).tobytes()
    if p.shape[0] == 8:
        return cell(p)
    return cell(p[:8, :8]) + cell(p[:8, 8:]) + cell(p[8:, :8]) + cell(p[8:, 8:])


# ---------- per-layer conversion ----------

class LayerPool:
    def __init__(self, L, gfx):
        self.L = L
        self.gfx = gfx
        self.chars = {}          # canonical key -> idx
        self.blobs = []          # canonical pens
        self.table = {}          # tile code -> tuple of (idx, flip) entries (1 for s1/s2, 4 quads for s3); blank tiles use character 0
        self.blank_codes = set()
        self.used_groups = set()
        n = 8 if L == 0 else 16
        self.add_char(np.full((n, n), 15, np.uint8))   # character 0 is the blank character, so a blank name draws nothing

    def add_char(self, pens):
        key, f = canon(pens)
        i = self.chars.get(key)
        if i is None:
            i = len(self.blobs)
            self.chars[key] = i
            canon_pens = flip_variants(pens)[f]  # canonical array (the variant with the smallest bytes)
            self.blobs.append(np.ascontiguousarray(canon_pens))
        return i, f

    def add_code(self, code):
        if code in self.table:
            return
        t = self.gfx.tile(self.L, code)
        if (t == 15).all():
            self.blank_codes.add(code)
            self.table[code] = ((0, 0),) * (1 if self.L < 2 else 4)
            return
        if self.L < 2:
            self.table[code] = (self.add_char(t),)
        else:
            self.table[code] = tuple(self.add_char(t[y:y + 16, x:x + 16]) for y, x in ((0, 0), (0, 16), (16, 0), (16, 16)))

    def char_blob(self):
        return b"".join(saturn_cells(b) for b in self.blobs)


# ---------- coverage ----------

def stage_coverage(runs, skip=()):
    """Tile coverage of a stage from evidence runs (evidence.Run): per layer the set of (code, attribute) pairs its normal map pages ever held in
    those runs. `skip` = run tags left out (held-out check). Returns (pairs per layer, normal bases per layer)."""
    cov = [set(), set(), set()]
    nb = [set(), set(), set()]
    for r in runs:
        if r.tag in skip:
            continue
        b = r.normal_bases()
        for L in range(3):
            nb[L] |= b[L]
            cov[L] |= r.layer_pairs(L, b[L])
    return cov, nb


def pools_from_pairs(gfx, cov):
    pools = [LayerPool(L, gfx) for L in range(3)]
    for L in range(3):
        for code in sorted({c for c, _ in cov[L]}):
            pools[L].add_code(code)
        for code, attr in cov[L]:
            if pools[L].table.get(code) and code not in pools[L].blank_codes:
                pools[L].used_groups.add(attr & 0x1f)
    return pools


# ---------- VRAM plan ----------

def plan(pools):
    """Place maps in A0, characters in A1, B0, B1, then the rest of A0. Returns the layout dict or raises ValueError."""
    maps = {  # layer -> (planes, plane_pages, bytes per plane)
        0: dict(pages=1, plane_pages=1, planes=4, shared=True, page_bytes=64 * 64 * 4),
        1: dict(pages=4, plane_pages=1, planes=4, shared=False, page_bytes=32 * 32 * 4),
        2: dict(pages=16, plane_pages=4, planes=4, shared=False, page_bytes=32 * 32 * 4),
    }
    a0 = 0
    for L in range(3):
        m = maps[L]
        pb = m["page_bytes"]
        plane_bytes = pb * m["plane_pages"]
        # plane address must be a multiple of the plane size (map register is in page units, low bits dropped)
        a0 = (a0 + plane_bytes - 1) // plane_bytes * plane_bytes
        m["base"] = a0
        m["bytes"] = pb * m["pages"]
        m["plane_addr"] = [a0 + (0 if m["shared"] else i * plane_bytes) for i in range(4)]
        a0 += m["bytes"]
    map_end = a0
    # sat_gfx.c writes the back colour at 0x7fffe and Stage 9's line table
    # at 0x7fe00. Keep the full aligned tail out of character allocations.
    back = 0x200
    free = [(1 * BANK, 2 * BANK), (2 * BANK, 3 * BANK), (3 * BANK, 4 * BANK - back), (map_end, BANK)]  # A1, B0, B1, A0 rest
    # characters: biggest pool first, whole pool in one region when it fits, else split by character
    order = sorted(range(3), key=lambda L: -len(pools[L].blobs) * CHAR_BYTES[L])
    cur = [list(r) for r in free]
    placed = {}
    for L in order:
        need = len(pools[L].blobs) * CHAR_BYTES[L]
        pieces = []
        if need == 0:
            placed[L] = [(1 * BANK, 0)]
            continue
        # Preserve the original bank preference on ties. Only usable space counts for fit.
        fits = [i for i, (lo, hi) in enumerate(cur) if hi - lo >= need]
        if fits:
            i = min(fits, key=lambda i: cur[i][1] - cur[i][0] + (back if i == 2 else 0))
            pieces.append((cur[i][0], need))
            cur[i][0] += need
        else:
            left = need
            for i, (lo, hi) in enumerate(cur):
                n = min(hi - lo, left) // CHAR_BYTES[L] * CHAR_BYTES[L]
                if n:
                    pieces.append((lo, n))
                    cur[i][0] += n
                    left -= n
                if not left:
                    break
            if left:
                raise ValueError("layer %d characters do not fit (%d bytes short)" % (L, left))
        placed[L] = pieces
    used = sum(len(pools[L].blobs) * CHAR_BYTES[L] for L in range(3))
    return dict(maps=maps, map_end=map_end, chars=placed, char_bytes=used, vram_used=map_end + used,
                free=512 * 1024 - back - (map_end + used))


def char_addr(layout, L, idx):
    """VRAM byte address of character idx of layer L."""
    cb = CHAR_BYTES[L]
    for base, size in layout["chars"][L]:
        n = size // cb
        if idx < n:
            return base + idx * cb
        idx -= n
    raise IndexError("character index out of range")


def banks_of_chars(layout, L):
    s = set()
    for base, size in layout["chars"][L]:
        if size:
            for a in range(base // BANK, (base + size - 1) // BANK + 1):
                s.add(a)
    return s


# ---------- CRAM banks ----------

def cram_plan(pools):
    nxt = 0
    out = []
    for L in range(3):
        tab = [0xFF] * 32
        for g in sorted(pools[L].used_groups):
            tab[g] = nxt
            nxt += 1
        out.append(tab)
    return out, nxt


# ---------- VDP2 register recipe ----------

BANKN = ["A0", "A1", "B0", "B1"]


def cycle_words(layout):
    """Fixed timing pattern: PN reads T0 (NBG0), T1 (NBG1), T2 (NBG2) in A0 (all maps live there); cell reads NBG1 T3, NBG0 T4,
    NBG2 T7 in every bank that holds that layer's characters; T5 no access, T6 CPU in every bank. Codes: NnPN = n, NnCG = n+4."""
    codes = {b: [0xF] * 8 for b in range(4)}
    for L, t in ((0, 0), (1, 1), (2, 2)):
        codes[0][t] = L                       # N<L>PN
    cg_t = {0: 4, 1: 3, 2: 7}
    for L in range(3):
        for b in banks_of_chars(layout, L):
            codes[b][cg_t[L]] = 4 + L
    for b in range(4):
        codes[b][6] = 0xE
    words = []
    for b in range(4):
        c = codes[b]
        lo = (c[0] << 12) | (c[1] << 8) | (c[2] << 4) | c[3]
        hi = (c[4] << 12) | (c[5] << 8) | (c[6] << 4) | c[7]
        words += [lo, hi]
    return words


def recipe(layout):
    m = layout["maps"]
    r = {}
    r[0x00] = 0x8001                         # TVMD: display on, 352 wide, 224 lines
    r[0x0E] = 0x1300                         # RAMCTL: CRAM mode 1, A and B split
    for off, w in zip(range(0x10, 0x20, 2), cycle_words(layout)):
        r[off] = w
    r[0x28] = 0x0000 | 0 | (0 << 8)          # CHCTLA: NBG0 8x8 16 colours; NBG1 below
    r[0x28] |= 1 << 8                        # NBG1 16x16 characters
    r[0x2A] = 1                              # CHCTLB: NBG2 16x16 characters, 16 colours
    r[0x30] = r[0x32] = r[0x34] = 0x0000     # PNCN: 2 word names, no supplement
    r[0x3A] = (0 << 0) | (0 << 2) | (3 << 4)  # PLSZ: NBG0 1x1, NBG1 1x1, NBG2 2x2 pages
    pb = {0: 0x4000, 1: 0x1000, 2: 0x1000}   # page bytes, 2 word names: 8x8 -> 0x4000, 16x16 -> 0x1000
    pl = {0: 1, 1: 1, 2: 4}                  # pages per plane
    regs = {}
    for L in range(3):
        vals = [a // pb[L] for a in m[L]["plane_addr"]]   # map register values (low bits are dropped by the plane size)
        regs[L] = vals
    r[0x3C] = (((regs[0][0] >> 6) & 7) << 0) | (((regs[1][0] >> 6) & 7) << 4) | (((regs[2][0] >> 6) & 7) << 8)
    for L, (ab, cd) in zip(range(3), ((0x40, 0x42), (0x44, 0x46), (0x48, 0x4A))):
        v = regs[L]
        r[ab] = (v[0] & 0x3F) | ((v[1] & 0x3F) << 8)
        r[cd] = (v[2] & 0x3F) | ((v[3] & 0x3F) << 8)
    r[0x20] = 0x0007                         # BGON: NBG0..2 on, transparency on (TPON bits 0)
    return r


# ---------- pack writer ----------

def _u16(x):
    return struct.pack(">H", x)


def build_tables(pool, layout, L):
    """Code table. Entry per code: s1/s2 one u16 = (flip << 14) | idx (idx < 16384); s3 four such u16. 0xFFFF = never seen (dense filler). Blank tiles use character 0."""
    codes = sorted(pool.table)
    lo, hi = (codes[0], codes[-1]) if codes else (0, 0)
    per = 1 if L < 2 else 4
    dense = (hi - lo + 1) * per * 2
    sparse = len(codes) * (2 + per * 2)
    ents = []
    for c in codes:
        t = pool.table[c]
        ent = []
        for k in range(per):
            idx, f = t[k]
            assert idx < 0x4000
            ent.append((f << 14) | idx)
        ents.append(ent)
    if dense <= sparse * 1.0 or L == 99:
        fmt = 0
        blob = bytearray(b"\xff" * dense)
        for c, ent in zip(codes, ents):
            for k, e in enumerate(ent):
                struct.pack_into(">H", blob, ((c - lo) * per + k) * 2, e)
        return fmt, lo, hi, len(codes), bytes(blob)
    blob = bytearray()
    for c, ent in zip(codes, ents):
        blob += _u16(c)
        for e in ent:
            blob += _u16(e)
    return 1, lo, hi, len(codes), bytes(blob)


def write_pack(st, pools, layout, cram, regs):
    """Layout (big endian), full field list in docs/notes/STAGES.md:
    header 0x20 | 3 layer records of 0x58 | recipe (u16 offset, u16 value) pairs | cram tables 3 x 32 bytes | per layer: code table, characters."""
    LR = 0x58
    reg_items = sorted(regs.items())
    recipe_bytes = b"".join(struct.pack(">HH", o, v) for o, v in reg_items)
    cram_bytes = b"".join(bytes(t) for t in cram)
    rec_off = 0x20 + 3 * LR
    cram_off = rec_off + len(recipe_bytes)
    cursor = (cram_off + len(cram_bytes) + 3) & ~3
    recs, parts = [], []
    for L in range(3):
        fmt, lo, hi, n, tb = build_tables(pools[L], layout, L)
        blob = pools[L].char_blob()
        m = layout["maps"][L]
        t_off = cursor
        cursor += (len(tb) + 3) & ~3
        c_off = cursor
        cursor += (len(blob) + 3) & ~3
        pieces = (list(layout["chars"][L]) + [(0, 0)] * 4)[:4]
        rec = struct.pack(">BBBBBBH", LAYER_NBG[L], CHAR_PX[L], 2, 1 if L == 2 else 0, fmt, 0, len(pools[L].blobs))
        rec += struct.pack(">IIIIIII", t_off, len(tb), c_off, len(blob), lo, hi, n)
        rec += struct.pack(">I", m["bytes"])
        rec += b"".join(struct.pack(">I", x) for x in m["plane_addr"])
        rec += b"".join(struct.pack(">II", x, y) for x, y in pieces)
        assert len(rec) == LR, len(rec)
        recs.append(rec)
        parts += [tb + b"\0" * (-len(tb) % 4), blob + b"\0" * (-len(blob) % 4)]
    head = struct.pack(">IHHHHIIII", MAGIC, VERSION, st, 3, len(reg_items), rec_off, cram_off, LR, layout["vram_used"])
    head += struct.pack(">I", 0)
    assert len(head) == 0x20
    out = bytearray(head)
    for r in recs:
        out += r
    out += recipe_bytes + cram_bytes
    out += b"\0" * (-len(out) % 4)
    for p in parts:
        out += p
    return bytes(out)


FLAG_EFFECT = 1


def write_effect_pack(move_id, pools):
    """Effect pack for one super move (MVSP v1, flags bit 0 set; docs/notes/STAGES.md "Effect packs"). pools: {layer 0..2: LayerPool}.
    Same container as a stage pack, but: no recipe, no VRAM placement (the runtime places the characters where the load/drop table says and
    builds the names itself), map bytes and plane addresses 0, character indices local to this pack, the CRAM table marks the palette groups
    the move uses (0 = used, 0xFF = unused; the runtime picks the banks)."""
    LR = 0x58
    layers = sorted(pools)
    rec_off = 0x20
    cram = [bytearray(b"\xff" * 32) for _ in range(3)]
    for L in layers:
        for g in pools[L].used_groups:
            cram[L][g] = 0
    cram_off = rec_off + len(layers) * LR
    cram_bytes = b"".join(bytes(t) for t in cram)
    cursor = (cram_off + len(cram_bytes) + 3) & ~3
    recs, parts = [], []
    char_total = 0
    for L in layers:
        fmt, lo, hi, n, tb = build_tables(pools[L], None, L)
        blob = pools[L].char_blob()
        char_total += len(blob)
        t_off = cursor
        cursor += (len(tb) + 3) & ~3
        c_off = cursor
        cursor += (len(blob) + 3) & ~3
        rec = struct.pack(">BBBBBBH", LAYER_NBG[L], CHAR_PX[L], 2, 1 if L == 2 else 0, fmt, 0, len(pools[L].blobs))
        rec += struct.pack(">IIIIIII", t_off, len(tb), c_off, len(blob), lo, hi, n)
        rec += struct.pack(">I", 0)
        rec += b"\0" * 16
        rec += b"\0" * 32
        assert len(rec) == LR, len(rec)
        recs.append(rec)
        parts += [tb + b"\0" * (-len(tb) % 4), blob + b"\0" * (-len(blob) % 4)]
    head = struct.pack(">IHHHHIIII", MAGIC, VERSION, move_id, len(layers), 0, 0, cram_off, LR, char_total)
    head += struct.pack(">I", FLAG_EFFECT)
    assert len(head) == 0x20
    out = bytearray(head)
    for r in recs:
        out += r
    out += cram_bytes
    out += b"\0" * (-len(out) % 4)
    for p_ in parts:
        out += p_
    return bytes(out)


def main(argv=None):
    import evidence as E
    W = os.environ["STG_WORK"]
    ap = argparse.ArgumentParser()
    ap.add_argument("stages", nargs="*", type=int)
    ap.add_argument("--out", default=W + "/packs")
    ap.add_argument("--extra", default=None, help="lane gfx 3: file of scroll cells the Saturn run found missing from a pack (live_stills.py missing_cells.txt: 'L<layer 1..3> S<stage hex> <code hex> g<palette group>'); each is added to its stage's coverage")
    a = ap.parse_args(argv)
    extra = {}
    if a.extra:
        for ln in open(a.extra):
            t = ln.split()
            if len(t) == 4 and t[0][0] == "L" and t[1][0] == "S":
                extra.setdefault(int(t[1][1:], 16), []).append((int(t[0][1:]) - 1, int(t[2], 16), int(t[3][1:])))
    os.makedirs(a.out, exist_ok=True)
    gfx = C.Gfx()
    for st in a.stages or range(12):
        runs = E.runs_of(st)
        cov, nb = stage_coverage(runs)
        for L, code, grp in extra.get(st, []):
            cov[L].add((code, grp))
        pools = pools_from_pairs(gfx, cov)
        layout = plan(pools)
        cram, nbanks = cram_plan(pools)
        regs = recipe(layout)
        pack = write_pack(st, pools, layout, cram, regs)
        open("%s/pack%d.mvsp" % (a.out, st), "wb").write(pack)
        rep = dict(stage=st, runs=[r.tag for r in runs], pack_bytes=len(pack), normal_bases=[sorted(hex(x) for x in b) for b in nb],
                   layers=[dict(layer=L + 1, codes=len(pools[L].table), blank=len(pools[L].blank_codes),
                                chars=len(pools[L].blobs), char_bytes=len(pools[L].blobs) * CHAR_BYTES[L],
                                map_bytes=layout["maps"][L]["bytes"], groups=len(pools[L].used_groups)) for L in range(3)],
                   cram_banks=nbanks, vram_used=layout["vram_used"], vram_free=layout["free"], regs={hex(k): v for k, v in regs.items()})
        json.dump(rep, open("%s/pack%d.json" % (a.out, st), "w"), indent=1)
        print(st, "pack", len(pack), "chars", [len(p.blobs) for p in pools], "vram KB %.0f" % (layout["vram_used"] / 1024), "cram banks", nbanks, flush=True)


if __name__ == "__main__":
    main()
