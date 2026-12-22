#!/usr/bin/env python3
"""arttier lane (MODELLED over MEASURED frame pointers): what deflated hrd pages would cost per game frame.
Replays the frame pointer of the four fighter structs from an at_tap.lua log (MEASURED, MAME), takes the tiles each frame record needs (static walk, HOST), runs a
3,072-tile LRU cache (the VDP1 tile cache of GATE-1) and counts the cache misses. Each miss reads one tile blob from a 4 KB data page of that fighter's CH file
(tools/gfx/char_sets.py). If the cart held deflated pages, a miss on a page that is not in a RAM page cache of P pages costs one inflate of 4 KB.
Usage: at_page.py <host-folder> <ch-folder> <ch_report.json> <out.json> <log>...   Cycle figure per page is a parameter (default 30,000 = 7.3 cycles a byte, lane gfx 3 flat model).
Everything here is MODELLED except the frame pointer stream."""
import sys, os, json, pickle, struct, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_hyper_lib as HL
H, CH, REP, outj = sys.argv[1:5]; logs = sys.argv[5:]
CYC = int(os.environ.get("AT_INFL_CYC", "30000")); TILECACHE = 3072
cats = pickle.load(open(os.path.join(H, "cats.pkl"), "rb"))
rep = json.load(open(REP))
page_of = {}   # ci -> {tile: data page}
for ci, v in cats.items():
    r = rep[v["name"]]
    b = open(os.path.join(CH, r["file"]), "rb").read()
    hp = r["head_pages"]; io = struct.unpack(">I", b[20:24])[0]
    d = {}
    for t in v["reg"]:
        e = struct.unpack(">I", b[io + 4 * (t - r["lo"]):io + 4 * (t - r["lo"]) + 4])[0]
        if e != 0xFFFFFFFF: d[t] = (ci, e >> 12)
    page_of[ci] = d
tilepage = {}
for ci, d in page_of.items(): tilepage.update(d)
fr_tiles = {}
for ci, v in cats.items():
    for fp, ts in v["frames"].items(): fr_tiles.setdefault(fp, {})[ci] = ts
res = {}
for P in (0, 16, 64, 128):
    res[P] = dict(frames=0, miss_frames=[], infl_frames=[])
for lg in logs:
    S, O, Lb, G = HL.load(lg)
    ev = collections.defaultdict(dict)       # frame -> {k: fp}
    for k in range(4):
        for f, c, an, cur, fp, lv, i in S[k]: ev[f][k] = (fp & 0xffffff, i // 2)
    cache = collections.OrderedDict()
    caches = {P: collections.OrderedDict() for P in res}
    state = {}
    for f in sorted(ev):
        for k, v in ev[f].items(): state[k] = v
        need = set()
        for k, (fp, ci) in state.items():
            t = fr_tiles.get(fp, {}).get(ci)
            if t: need |= t
        miss = [t for t in need if t not in cache]
        for t in need: cache[t] = 1; cache.move_to_end(t)
        while len(cache) > TILECACHE: cache.popitem(last=False)
        if not miss: continue
        pages = {tilepage[t] for t in miss if t in tilepage}
        for P, pc in caches.items():
            inf = 0
            for pg in pages:
                if P and pg in pc: pc.move_to_end(pg); continue
                inf += 1
                if P: pc[pg] = 1
            if P:
                while len(pc) > P: pc.popitem(last=False)
            res[P]["infl_frames"].append(inf)
        for P in res: res[P]["miss_frames"].append(len(miss))
out = {}
for P, r in res.items():
    a = sorted(r["infl_frames"]); m = sorted(r["miss_frames"])
    if not a: continue
    n = len(a); mean = sum(a) / n
    out[P] = dict(miss_events=n, misses_mean=round(sum(m) / n, 1), misses_p99=m[int(.99 * (n - 1))], misses_max=m[-1], infl_pages_mean=round(mean, 2), infl_pages_p99=a[int(.99 * (n - 1))], infl_pages_max=a[-1],
                  infl_frac_frame_mean=round(mean * CYC / 477000, 3), infl_frac_frame_p99=round(a[int(.99 * (n - 1))] * CYC / 477000, 2), infl_frac_frame_max=round(a[-1] * CYC / 477000, 2))
    print("page cache %3d pages: miss events %d, tile misses mean %.1f p99 %d max %d | inflates mean %.2f p99 %d max %d | of a 60 Hz frame (477k cycles) mean %.3f p99 %.2f max %.2f" % (
        P, n, sum(m) / n, m[int(.99 * (n - 1))], m[-1], mean, a[int(.99 * (n - 1))], a[-1], mean * CYC / 477000, a[int(.99 * (n - 1))] * CYC / 477000, a[-1] * CYC / 477000))
json.dump(out, open(outj, "w"), indent=1)
