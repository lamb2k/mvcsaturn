#!/usr/bin/env python3
"""artq lane: parameter sweep driver (HOST). Tasks are dicts {ci, kind: A|B|C, ...}; results are appended as json lines. usage: artq_sweep.py OUT.jsonl TASKS.json [workers]
A: emax dmax prot N          full resolution near lossless (artq_lossy)
B: s mode offs               shrink to s x s (mode plain | sel), no lossy
C: s mode offs emax dmax prot N   shrink then near lossless on the stored tiles"""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ProcessPoolExecutor
_c = {}
def ctx(ci, nframes):
    import artq_lib as Q, artq_eval as E
    k = (ci, nframes)
    if k not in _c:
        f = Q.Fighter(ci); pal = Q.load_palettes().get(ci); _c[k] = (f, pal, E.Sample(f, nframes), f.size()["pages_f"])
    return _c[k]

def run(task):
    import artq_lib as Q, artq_lossy as AL, artq_shrink as SH
    t0 = time.time(); ci = task["ci"]; f, pal, S, base = ctx(ci, task.get("frames", 60)); kind = task["kind"]; out = dict(task); out["base_pages"] = base
    if task.get("nopal"): pal = None
    if kind == "A":
        px, st = AL.lossy(f, task["emax"], task["dmax"], task.get("prot", "sil"), pal, task.get("N", 4096))
        r = Q.size_n(f.codes, Q.pack(px), task.get("N", 4096)); m = S.run_tiles(px, Q.load_palettes().get(ci))
        out.update(pages=r["pages_f"], **{"st_" + k: v for k, v in st.items()}, **m)
    else:
        sh = SH.Shrunk(f, (task["s"], task["s"]), task.get("mode", "plain"), pal, tuple(task.get("offs", (0,))))
        if kind == "B": pages = sh.size()["pages_f"]; st = {}
        else: pages, st = SH.lossy_stored(sh, task["emax"], task["dmax"], task.get("prot", "sil"), task.get("N", 4096))
        m = S.run(sh.canvas_of, Q.load_palettes().get(ci)); out.update(pages=pages, **{"st_" + k: v for k, v in st.items()}, **m)
    out["secs"] = round(time.time() - t0, 1); return out

if __name__ == "__main__":
    outp, tf = sys.argv[1], sys.argv[2]; nw = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    tasks = json.load(open(tf)); done = set()
    if os.path.exists(outp):
        for l in open(outp):
            d = json.loads(l); done.add(json.dumps({k: d[k] for k in d if k in tasks[0] or k in ("ci", "kind")}, sort_keys=True))
    with ProcessPoolExecutor(nw) as ex, open(outp, "a") as fo:
        for r in ex.map(run, tasks):
            fo.write(json.dumps(r) + "\n"); fo.flush()
            print(r["ci"], r["kind"], {k: r[k] for k in r if k in ("s", "mode", "emax", "dmax", "prot", "N")}, "pages %.1f/%.1f" % (r["pages"], r["base_pages"]), "mis %.1f ssim %s outl %s" % (r["mismatch_pct"], r.get("ssim"), r.get("outline_mismatch_pct")), r["secs"], flush=True)
