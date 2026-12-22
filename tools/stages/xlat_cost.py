#!/usr/bin/env python3
"""SH-2 cost of translating CPS2 map RAM into VDP2 pattern names every frame (lane stages2). MODELLED, hardware UNRUN.

1. Cycles per translated map entry: the kernel in model/xlat_model.c (compiled for SH-2) runs over Yabause's sh2int.c on flat RAM (model/xlat_driver.c),
   on a real map page from a capture, with the pack's real code table, CRAM table, character address table and position table. The model's output
   map is compared word for word with render.translate (the host reference), so the kernel is proven equal before its cycles are used.
2. Per frame workload: capture.lua's mapstat.txt gives, for every frame of the fight scene and every 16 KB scroll RAM page, the words written, words
   changed and entries changed. A page is a scroll 1, 2 or 3 map (scroll 3 costs four names per entry) from the base registers in regw.txt.
   cost(frame) = sum over pages of entries * cycles per entry of that layer, for two bounds: entries CHANGED (the hook compares and skips equal writes)
   and entries TOUCHED, taken as words written (the hook translates on every map word store: a bound, an entry costs at most one translate per word).
   Plus the hook itself: m_mark per written word.
usage: xlat_cost.py [stage ...]      env STG_WORK, JO-built model in $STG_WORK/../model (see model_run.sh)
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cps2layers as C
import convert as V
import evidence as E
import render as R

W = os.environ["STG_WORK"]
MODEL = os.environ.get("STG_MODEL", os.path.dirname(W.rstrip("/")) + "/model")
HZ = 28_636_360          # SH-2 clock, NTSC
FRAME = HZ // 60
RAM = 0x06100000


def wslpath(p):
    p = p.replace(chr(92), "/")
    return "/mnt/" + p[0].lower() + p[2:] if len(p) > 1 and p[1] == ":" else p


def run_job(fid, ctx_addr, blob, dst_addr, dst_len, mark_count=0):
    job = struct.pack(">IIIIIIII", 0x584C4A42, ctx_addr, fid, RAM, len(blob), dst_addr, dst_len, mark_count) + blob
    d = W + "/xlat_job"
    os.makedirs(d, exist_ok=True)
    open(d + "/job.bin", "wb").write(job)
    cmd = "cd %s && ./xlat_driver xlat_model.elf xlat_model.sym %s/job.bin %s/out.json %s/dst.bin" % (wslpath(MODEL), wslpath(d), wslpath(d), wslpath(d))
    r = subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True)
    if r.returncode:
        raise RuntimeError((r.stdout + r.stderr).decode("utf-8", "replace").replace(chr(0), ""))
    out = json.load(open(d + "/out.json"))
    dst = open(d + "/dst.bin", "rb").read() if dst_len else b""
    return out, dst


def entry_pos(L, idx):
    """CPS2 entry index -> (row, col) of the map cell (inverse of cps2layers.tile_index)."""
    if L == 0:
        return (idx & 0x1f) | ((idx >> 11) << 5), (idx >> 5) & 0x3f
    if L == 1:
        return (idx & 0x0f) | (((idx >> 10) & 3) << 4), (idx >> 4) & 0x3f
    return (idx & 0x07) | (((idx >> 9) & 7) << 3), (idx >> 3) & 0x3f


def name_offset(L, cy, cx, planes_rel):
    """byte offset of the name at name-grid (cy, cx) inside the layer's map region (planes_rel: plane address minus the region base)."""
    if L == 0:
        return planes_rel[0] + (cy * 64 + cx) * 4
    if L == 1:
        return planes_rel[(cy >> 5) * 2 + (cx >> 5)] + ((cy & 31) * 32 + (cx & 31)) * 4
    pl = planes_rel[(cy >> 6) * 2 + (cx >> 6)]
    page = ((cy & 63) >> 5) * 2 + ((cx & 63) >> 5)
    return pl + page * 0x1000 + ((cy & 31) * 32 + (cx & 31)) * 4


def build_job(pack, L, cap, cram_img):
    """-> (blob bytes, ctx addr, dst addr, dst len, list of entry indices, expected dst bytes from the host reference)."""
    ly = pack.layers[L]
    per = 4 if ly["quads"] else 1
    lo, hi = ly["lo"], ly["hi"]
    span = hi - lo + 1
    # dense table from the pack's lookup (works for dense and sparse packs)
    tab = np.full(span * per, 0xFFFF, np.uint16)
    for c in range(lo, hi + 1):
        e = pack.lookup(L, c)
        if e is not None:
            tab[(c - lo) * per:(c - lo) * per + per] = e
    nch = ly["nch"]
    naddr = np.array([pack.char_addr(L, i) // 32 for i in range(nch)], np.uint16)
    cram = np.array(pack.cram[L], np.uint8)
    base = min(ly["planes"])
    planes_rel = [p - base for p in ly["planes"]]
    pos = np.zeros(4096, np.uint32)
    for i in range(4096):
        r, c = entry_pos(L, i)
        pos[i] = name_offset(L, r * (2 if per == 4 else 1), c * (2 if per == 4 else 1), planes_rel)
    dst_len = {0: 0x4000, 1: 0x4000, 2: 0x10000}[L]
    ent_words = np.array(cap.w[cap.base(L):cap.base(L) + 8192], dtype=">u2")
    idx_list = np.arange(4096, dtype=">u2")
    # layout in RAM
    parts = []
    off = 0

    def add(b, al=4):
        nonlocal off
        off = (off + al - 1) // al * al
        a = RAM + off
        parts.append((off, b))
        off += len(b)
        return a
    a_ctx = add(b"\0" * 48)
    a_cram = add(cram.tobytes())
    a_list = add(idx_list.tobytes())
    a_tab = add(tab.astype(">u2").tobytes())
    a_nad = add(naddr.astype(">u2").tobytes())
    a_pos = add(pos.astype(">u4").tobytes())
    a_src = add(ent_words.tobytes())
    a_dst = add(b"\0" * dst_len, 16)
    ctx = struct.pack(">IIIIIIIIIIII", a_src, a_list, 4096, a_tab, lo, span, a_cram, a_nad, a_pos, a_dst, 0x80, 0)
    parts[0] = (0, ctx)
    blob = bytearray(off)
    for o, b in parts:
        blob[o:o + len(b)] = b
    return bytes(blob), a_ctx, a_dst, dst_len, base, planes_rel


def reference_map(pack, L, cap, base):
    """host translate() into a scratch VRAM; returns the layer's map region bytes in the same layout as the kernel's dst."""
    vram = np.zeros(512 * 1024, np.uint8)
    R.translate(pack, vram, cap)
    n = {0: 0x4000, 1: 0x4000, 2: 0x10000}[L]
    return bytes(vram[base:base + n])


def per_entry_cycles(st, run, cap_frame):
    gfx = C.Gfx()
    runs = E.runs_of(st)
    cov, _ = V.stage_coverage(runs)
    pools = V.pools_from_pairs(gfx, cov)
    layout = V.plan(pools)
    pack_bytes = V.write_pack(st, pools, layout, V.cram_plan(pools)[0], V.recipe(layout))
    pack = R.Pack(pack_bytes)
    cap = run.cap_state(cap_frame)
    res = {}
    for L in range(3):
        blob, a_ctx, a_dst, dst_len, base, planes_rel = build_job(pack, L, cap, None)
        out, dst = run_job(3 if L == 2 else 1, a_ctx, blob, a_dst, dst_len)
        ref = reference_map(pack, L, cap, base)
        # the kernel wrote every entry; compare words (the reference leaves unwritten names zero as well)
        ok = dst == ref
        res[L] = dict(cycles=out["cycles"], instr=out["instructions"], per_entry=out["cycles"] / 4096, ipe=out["instructions"] / 4096,
                      miss=out["miss"], equal=ok, mismatch_words=int(sum(1 for i in range(0, dst_len, 2) if dst[i:i + 2] != ref[i:i + 2])))
    # hook cost: m_mark over 4096 indices
    idx = np.random.RandomState(1).randint(0, 4096, 2000).astype(">u2")
    ib = idx.tobytes()
    out, _ = run_job(9, RAM + 8192, ib + b"\x00" * (8192 - len(ib)) + b"\x00" * 1024, RAM, 0, mark_count=len(idx))
    # m_mark(bitmap, idx): the indices are read from the start of the blob (2 bytes each), the bitmap lives at RAM + 8192
    res["mark"] = dict(cycles=out["cycles"], per_call=out["cycles"] / len(idx))
    return res


def main(argv):
    stages = [int(x) for x in argv] or list(range(12))
    summary = {}
    ent = {}
    for st in stages:
        runs = E.runs_of(st)
        run = runs[0]
        nbs = run.normal_bases()
        plain = [c for c in run.caps if all(run.tl.end_state(c)[0][1 + L] in nbs[L] for L in range(3))]
        cap_frame = plain[len(plain) // 2]
        ent[st] = per_entry_cycles(st, run, cap_frame)
        e = ent[st]
        print("stage", st, "cap", cap_frame, {L: (round(e[L]["per_entry"], 1), e[L]["equal"], e[L]["miss"]) for L in range(3)}, "mark/write", round(e["mark"]["per_call"], 1), flush=True)
        nb_all = [set(), set(), set()]
        for r in runs:
            for L, b in enumerate(r.normal_bases()):
                nb_all[L] |= b
        dbl = {L + 1: sorted(hex(x) for x in nb_all[L]) for L in range(3) if len(nb_all[L]) > 1}
        flips = 0
        npic = 0
        for r in runs:
            prev = None
            for k in range(r.win[0] + 5, r.win[1]):
                a = r.tl.end_state(k)[0]
                cur = tuple(a[1:4])
                if prev is not None:
                    flips += sum(1 for L in range(3) if cur[L] != prev[L] and L + 1 in dbl)
                prev = cur
                npic += 1
        costs_ch, costs_w = [], []
        pages_total = []
        for r in runs:
            nb = r.normal_bases()
            # page -> layer from the base registers over the window (a page is the map of the layer it was most often the base of)
            usage = {}
            for k in range(r.win[0] + 5, r.win[1]):
                a, _ = r.tl.end_state(k)
                for L in range(3):
                    p = E.page_of(a[1 + L])
                    usage.setdefault(p, {}).setdefault(L, 0)
                    usage[p][L] += 1
            page_layer = {p: max(d, key=d.get) for p, d in usage.items()}
            ms = r.mapstat()
            for k in range(r.win[0] + 5, r.win[1]):
                pg = ms.get(k, {})
                cch = cw = 0.0
                mk = 0
                for p, (w, c, n) in pg.items():
                    if p not in page_layer:
                        continue
                    L = page_layer[p]
                    cch += n * e[L]["per_entry"]
                    cw += min(w, 4096) * e[L]["per_entry"]
                    mk += w
                costs_ch.append(cch + mk * e["mark"]["per_call"] * 0)    # hook cost reported separately
                costs_w.append(cw)
                pages_total.append(mk)
        arr = np.array(costs_ch)
        arw = np.array(costs_w)
        marks = np.array(pages_total)
        summary[st] = dict(double_buffered_layers=dbl, base_flips_per_1000_pictures=round(1000 * flips / max(1, npic), 2), frames=len(arr), per_entry={L: e[L]["per_entry"] for L in range(3)}, mark_per_write=e["mark"]["per_call"],
                           changed=dict(mean=float(arr.mean()), p99=float(np.percentile(arr, 99)), max=float(arr.max()), mean_pct=float(arr.mean() / FRAME * 100),
                                        p99_pct=float(np.percentile(arr, 99) / FRAME * 100), max_pct=float(arr.max() / FRAME * 100)),
                           touched=dict(mean=float(arw.mean()), p99=float(np.percentile(arw, 99)), max=float(arw.max()), mean_pct=float(arw.mean() / FRAME * 100),
                                        p99_pct=float(np.percentile(arw, 99) / FRAME * 100), max_pct=float(arw.max() / FRAME * 100)),
                           hook=dict(writes_mean=float(marks.mean()), writes_max=int(marks.max()), mean_pct=float(marks.mean() * e["mark"]["per_call"] / FRAME * 100),
                                     max_pct=float(marks.max() * e["mark"]["per_call"] / FRAME * 100)))
        s = summary[st]
        print("   double buffered map pages (layer: base values):", dbl, "flips per 1000 pictures", round(1000 * flips / max(1, npic), 2))
        print("   frames %d  changed-entries cost: mean %.0f cyc (%.2f%% of a frame) p99 %.2f%% max %.2f%%   touched bound: mean %.2f%% max %.2f%%   hook mean %.2f%%" % (
            s["frames"], s["changed"]["mean"], s["changed"]["mean_pct"], s["changed"]["p99_pct"], s["changed"]["max_pct"], s["touched"]["mean_pct"], s["touched"]["max_pct"],
            s["hook"]["mean_pct"]), flush=True)
    json.dump(summary, open(W + "/xlat_cost.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
