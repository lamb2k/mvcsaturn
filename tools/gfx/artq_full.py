#!/usr/bin/env python3
"""artq lane (2026-11-16): FULL SIZE fighter art (no shrink) in the art75 file formats (MVT4 byte coder, MVT5 left / la pixel coders: compact tile index, nibble Huffman for raw half rows), measured with the real writer
(art75_build.build, HOST file bytes), optionally with near lossless tiles (artq_lossy) written into the tile source first. No block table is needed (no shrunk blocks): every tile sits at its CPS code.
usage: artq_full.py OUT.jsonl [--mxdir DIR] [--lossy emax,dmax,prot] [--cis 6,2,5,1,12,10,3,7] [--modes none,left,la] [--check] [--workers N]"""
import os, sys, json, argparse, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ProcessPoolExecutor

def job(a):
    ci, modes, lossy, check, outdir = a
    import numpy as np, mixed_plan as P, art75_build as B, artq_lib as Q, codec
    t0 = time.time(); E = P.env(); p = P.plan(ci, dict(P.RULES["tiers"]["T0_full"]))
    assert not p["shrunk"], "full size plan must have no shrunk blocks"
    note = {}; qual = {}
    if lossy:
        import artq_lossy as AL, artq_eval as EV
        f = Q.Fighter(ci); pal = Q.load_palettes().get(ci); emax, dmax, prot = lossy
        px, st = AL.lossy(f, emax, dmax, prot, pal); note = st
        qual = EV.Sample(f, 60).run_tiles(px, pal)
        tiles = np.array(E["tiles"]); tb = Q.pack(px)
        for c, b in zip(f.codes, tb): tiles[c] = np.frombuffer(b, np.uint8)
        E["tiles"] = tiles
    res = []
    for mode in modes:
        pm = None if mode == "none" else mode; dn = 4096 if pm is None else 256
        blob, r = B.build(ci, p, pm, dn)
        # symbol count per stored tile (Huffman symbols the decoder reads): MODELLED cycles = 36.6 per symbol + 60 (ARTZ.md / ART75.md cost method)
        codes, tb, blocks, vtop = B.layout(p); nz = [t for t in tb if t is not None]
        H = [codec.halves_of(t) for t in nz]; hd = codec.build_half_dict(codec.need_halves(H), dn); hidx = {v: i for i, v in enumerate(hd)}
        syms = [len(B.tile_syms(t, hidx, pm)) for t in nz]
        if outdir:
            os.makedirs(outdir, exist_ok=True); open(os.path.join(outdir, "MX%02d.BIN" % ci), "wb").write(blob + bytes(-len(blob) % 4096))   # one file per index, padded to whole 4 KB cart pages (the loader reads pages); mode la or left or none (MVT4); the magic tells which
        out = dict(ci=ci, mode=mode, lossy=lossy, pages_f=r["pages_f"], file_bytes=r["file_bytes"], tiles=r["tiles"], parts=r["parts"], secs=round(time.time() - t0),
                   syms_mean=float(np.mean(syms)), syms_p95=float(np.percentile(syms, 95)), cycles_model=float(36.6 * np.mean(syms) + 60), cycles_model_p95=float(36.6 * np.percentile(syms, 95) + 60), hrd_cycles_mean=note.get("cycles_mean"), quality=qual, tags=note.get("tags"))
        if check:
            bad, nt, nb = B.check(blob, p); out["check_bad"] = bad
        res.append(out)
    return res

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--lossy", default=""); ap.add_argument("--cis", default="6,2,5,1,12,10,3,7"); ap.add_argument("--modes", default="none,left,la"); ap.add_argument("--check", action="store_true"); ap.add_argument("--mxdir", default="", help="write MXnn.BIN (nn = index) into this folder (use one mode); named --mxdir"); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(); ls = None
    if a.lossy: e, d, pr = a.lossy.split(","); ls = (int(e), float(d), pr)
    tasks = [(int(c), a.modes.split(","), ls, a.check, a.mxdir) for c in a.cis.split(",")]
    with ProcessPoolExecutor(a.workers) as ex, open(a.out, "a") as fo:
        for rs in ex.map(job, tasks):
            for r in rs:
                fo.write(json.dumps(r) + chr(10)); fo.flush()
                print(r['ci'], r['mode'], r['lossy'], 'pages %.1f' % r['pages_f'], 'cyc %.0f' % r['cycles_model'], r.get('check_bad'), r['secs'], flush=True)
