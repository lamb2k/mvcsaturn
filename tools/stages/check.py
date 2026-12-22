#!/usr/bin/env python3
"""Stage check: for every stage, for every captured frame, render the pack through the VDP2 model and compare with MAME's
layer-only still (sprites hidden); changed-pixel share by kit/tools/lookdiff.py's rule (a pixel changes when any channel differs
by more than the threshold); plus VRAM use per bank and vdp2_cycle_check on the planned registers.

usage: check.py [stage ...] [--threshold 24] [--stills DIR]      env STG_WORK (evidence folder)
Writes $STG_WORK/stills/stN_<frame>_{ours,mame,pair}.png (outside git) and $STG_WORK/check.json (check_holdout.json with --holdout).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit", "tools"))
import cps2layers as C
import render as R
import convert as V
import vdp2_cycle_check as CY

W = os.environ["STG_WORK"]
BANKS = ["A0", "A1", "B0", "B1"]


def norm(p):
    return p.replace(chr(92), "/")


def cycle_check(pack: R.Pack, layout):
    """Judge the pack's register recipe, all layer subsets, with the real map and cell banks."""
    regs = dict(pack.regs)
    spec = {"layers": {}}
    for L in range(3):
        cb = sorted(BANKS[b] for b in V.banks_of_chars(layout, L))
        spec["layers"]["nbg%d" % L] = {"cell_banks": cb}
    errs, warns, info = [], [], []
    for mask in range(1, 8):
        regs[CY.BGON] = mask
        e, w, i = CY.judge_regs(regs, spec)
        errs += ["subset %d: %s" % (mask, x) for x in e]
        warns += w
        info += i
    return errs, sorted(set(warns)), sorted(set(info))


def run_cli_spec(st, layout, words):
    """Write the planned register set as a spec file and run kit/tools/vdp2_cycle_check.py on it exactly as the build gate would."""
    import subprocess
    spec = {"cycles": ["0x%04x" % w for w in words], "ramctl": 0x1300,
            "layers": {"nbg%d" % L: {"colours": 16, "reduction": 1, "map_banks": ["A0"],
                                     "cell_banks": sorted(BANKS[b] for b in V.banks_of_chars(layout, L))} for L in range(3)},
            "profiles": {"all three": [0, 1, 2], "scroll 2+3": [1, 2], "scroll 1+2": [0, 1], "scroll 1+3": [0, 2], "scroll 1": [0], "scroll 2": [1], "scroll 3": [2]}}
    os.makedirs(W + "/specs", exist_ok=True)
    p = "%s/specs/st%d.json" % (W, st)
    json.dump(spec, open(p, "w"), indent=1)
    r = subprocess.run([sys.executable, os.path.join(HERE, "..", "..", "kit", "tools", "vdp2_cycle_check.py"), p], capture_output=True, text=True)
    return r.returncode, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()


def render_cap(pack, vram0, run, frame, threshold):
    """Render one capture frame of an evidence run through the pack; compare with MAME's sprites-hidden still. -> (row dict, ours, mame)."""
    cap = run.cap_state(frame)
    segs = run.tl.segments(frame)
    cram_img = R.make_cram(pack, cap.pal)
    img, cnt = R.frame(pack, vram0.copy(), cram_img, cap, cap.pal, segs)
    ref = np.array(Image.open("%s/snap/cap_%05d.png" % (run.dir, frame)).convert("RGB"))[:, R.CROP_L:R.CROP_L + R.OUT_W]
    err = np.abs(img.astype(int) - ref.astype(int)).max(axis=2)
    changed = err > threshold
    return dict(run=run.tag, frame=frame, changed_pct=round(100 * float(changed.mean()), 4), max_err=int(err.max()), missing=cnt["missing"],
                unseen=cnt["unseen_group"], segments=len(segs)), img, ref, changed


def main(argv=None):
    import evidence as E
    ap = argparse.ArgumentParser()
    ap.add_argument("stages", nargs="*", type=int)
    ap.add_argument("--threshold", type=int, default=24)
    ap.add_argument("--holdout", action="store_true", help="leave-one-run-out: each run's caps are drawn by a pack built from the OTHER runs only")
    ap.add_argument("--sheets", action="store_true", help="write pair images (ours | MAME | diff) for the frames that differ, and one per stage")
    a = ap.parse_args(argv)
    tag = "_holdout" if a.holdout else ""
    os.makedirs(W + "/stills" + tag, exist_ok=True)
    gfx = C.Gfx()
    res = {}
    for st in a.stages or range(12):
        runs = E.runs_of(st)
        cov_all, nb_all = V.stage_coverage(runs)
        rows = []
        pools_all = V.pools_from_pairs(gfx, cov_all)
        layout = V.plan(pools_all)
        cram, nbanks = V.cram_plan(pools_all)
        pack_bytes_all = V.write_pack(st, pools_all, layout, cram, V.recipe(layout))
        open("%s/packs/pack%d.mvsp" % (W, st), "wb").write(pack_bytes_all)
        for r in runs:
            if a.holdout:
                cov, _ = V.stage_coverage(runs, skip={r.tag})
                pools = V.pools_from_pairs(gfx, cov)
                lay = V.plan(pools)
                pk = V.write_pack(st, pools, lay, V.cram_plan(pools)[0], V.recipe(lay))
            else:
                pk = pack_bytes_all
            pack = R.Pack(pk)
            vram0 = R.load_stage(pack)
            for fr in r.caps:
                cap = r.cap_state(fr)
                effect = any(cap.a[1 + L] not in nb_all[L] for L in range(3))
                row, img, ref, changed = render_cap(pack, vram0, r, fr, a.threshold)
                row["effect_map"] = effect
                rows.append(row)
                if a.sheets and (row["changed_pct"] > 0 or fr == r.caps[0]):
                    d = np.zeros_like(ref)
                    d[changed] = (255, 0, 0)
                    Image.fromarray(np.concatenate([img, ref, d], axis=1)).save("%s/stills%s/st%d_%s_%d_pair.png" % (W, tag, st, r.tag, fr))
        errs, warns, info = cycle_check(R.Pack(pack_bytes_all), layout)
        cli_rc, cli_line = run_cli_spec(st, layout, V.cycle_words(layout))
        if cli_rc:
            errs.append("CLI spec check exit %d: %s" % (cli_rc, cli_line))
        used = layout["vram_used"]
        res[st] = dict(frames=rows, vram_total=used, vram_free=layout["free"], map_bytes=layout["map_end"], char_bytes=layout["char_bytes"],
                       cram_banks=nbanks, pack_bytes=len(pack_bytes_all), runs=[r.tag for r in runs],
                       shared_s2_s3_bytes=len(set(pools_all[1].chars) & set(pools_all[2].chars)) * V.CHAR_BYTES[1],
                       chars=[len(p.blobs) for p in pools_all], codes=[len(p.table) for p in pools_all], groups=[len(p.used_groups) for p in pools_all],
                       cycle=dict(words=["%04x" % w for w in V.cycle_words(layout)], errors=errs, warnings=warns, info=info,
                                  verdict="FAIL" if errs else "PASS", cli_exit=cli_rc, cli=cli_line))
        plain = [x for x in rows if not x["effect_map"]]
        bad = [x for x in plain if x["changed_pct"] > 0]
        print("stage %2d %s frames %d (effect %d)  changed frames %d  worst %.4f%%  missing %d  vram %5.1f KB (free %5.1f)  cram %2d  cycle %s" % (
            st, "HELD-OUT" if a.holdout else "in-sample", len(plain), len(rows) - len(plain), len(bad), max([x["changed_pct"] for x in plain] or [0]),
            sum(sum(x["missing"]) for x in plain), used / 1024, layout["free"] / 1024, nbanks, res[st]["cycle"]["verdict"]), flush=True)
    json.dump(res, open(W + "/check%s.json" % tag, "w"), indent=1)


if __name__ == "__main__":
    main()
