#!/usr/bin/env python3
"""Markdown tables for the stages2 write-up from the JSON files the other tools leave in $STG_WORK (check.json, check_holdout.json, census2.json,
effects.json, effects_check*.json, xlat_cost.json). Prints to stdout; the numbers in docs/notes/STAGES.md are pasted from here.
usage: report.py [coverage|raster|effects|fit|xlat]
"""
import collections
import json
import os
import sys

W = os.environ["STG_WORK"]


def load(n):
    return json.load(open(W + "/" + n))


def coverage():
    a, h = load("check.json"), load("check_holdout.json")
    print("| Stage | Runs | Frames drawn (no effect) | In-sample changed | Held-out changed | Worst held-out % | Effect frames (not in this table) |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    tot = [0, 0, 0, 0]
    for st in sorted(a, key=int):
        fa = [x for x in a[st]["frames"] if not x["effect_map"]]
        fh = [x for x in h[st]["frames"] if not x["effect_map"]]
        ca = sum(1 for x in fa if x["changed_pct"] > 0)
        ch = sum(1 for x in fh if x["changed_pct"] > 0)
        print("| %s | %d | %d | %d | %d | %.2f | %d |" % (st, len(a[st]["runs"]), len(fh), ca, ch, max([x["changed_pct"] for x in fh] or [0]), len(h[st]["frames"]) - len(fh)))
        tot[0] += len(fh); tot[1] += ca; tot[2] += ch; tot[3] += len(h[st]["frames"]) - len(fh)
    print("| all | | %d | %d | %d | | %d |" % tuple(tot))


def fit():
    a = load("check.json")
    print("| Stage | Characters KB | Maps KB | Used KB | Free KB | CRAM banks | Pack KB | Cycle check |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for st in sorted(a, key=int):
        r = a[st]
        print("| %s | %.0f | %.0f | %.1f | %.1f | %d | %.0f | %s |" % (st, r["char_bytes"] / 1024, r["map_bytes"] / 1024, r["vram_total"] / 1024, r["vram_free"] / 1024,
                                                                   r["cram_banks"], r["pack_bytes"] / 1024, r["cycle"]["verdict"]))


def raster():
    c = load("census2.json")
    print("| Stage | Pictures | Raster split pictures | Splits where the two register sets differ | What differs | Row scroll pictures |")
    print("| --- | --- | --- | --- | --- | --- |")
    for st in sorted(c, key=int):
        r = c[st]
        print("| %s | %d | %d | %d | %s | %d |" % (st, r["pictures"], r["split_pictures"], r["differing_pictures"], ", ".join(sorted(r["registers_that_differ"])) or "-", r["rowscroll_pictures"]))


def effects():
    rows = load("effects.json")
    print("| Move | Seen | Stages | Frames | Layers (characters of the union, tile codes) | One episode: characters | KB of the union | Palette groups | Gated off |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        lay = "; ".join("scroll %d: %d, %d" % (int(L) + 1, d["chars"], d["codes"]) for L, d in sorted(r["layers"].items()))
        grp = "; ".join("s%d %d" % (int(L) + 1, len(d["groups"])) for L, d in sorted(r["layers"].items()))
        go = ",".join(str(i + 1) for i, x in enumerate(r["gated_off"]) if x) or "none"
        print("| %d | %d | %s | %d-%d | %s | %d-%d | %.1f | %s | %s |" % (r["move"], r["seen"], " ".join(str(s) for s in r["stages"]), r["frames"][0], r["frames"][1], lay, r["episode_chars"][0], r["episode_chars"][1], r["bytes_total"] / 1024, grp, go))


def loaddrop():
    rows = load("effects.json")
    chk = load("check.json")
    print("| Stage | Free KB (stage pack) | Moves seen here | Fit alongside | Need a drop | Do not fit even with the drop | Largest move that fits alongside KB |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for st in range(12):
        seen = [r for r in rows if st in r["stages"]]
        al = [r for r in rows if r["fit"].get(str(st), {}).get("fits")]
        dr = [r for r in rows if r["fit"].get(str(st)) and not r["fit"][str(st)]["fits"] and r["fit"][str(st)]["fits_with_drop"]]
        no = [r for r in rows if r["fit"].get(str(st)) and not r["fit"][str(st)]["fits_with_drop"]]
        big = max([r["fit"][str(st)]["new_bytes"] for r in al] or [0])
        print("| %d | %.1f | %d | %d of %d | %d | %d | %.1f |" % (st, chk[str(st)]["vram_free"] / 1024, len(seen), len(al), len(rows), len(dr), len(no), big / 1024))


def xlat():
    x = load("xlat_cost.json")
    print("| Stage | Pictures | Cycles per entry s1 / s2 / s3 | Mean cycles per picture (changed entries) | p99 % of a picture | max % | Touched bound mean % | max % | Hook mean % | Double buffered |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for st in sorted(x, key=int):
        r = x[st]
        pe = r["per_entry"]
        print("| %s | %d | %.0f / %.0f / %.0f | %.0f (%.2f %%) | %.2f | %.2f | %.2f | %.1f | %.2f | %s |" % (
            st, r["frames"], pe["0"], pe["1"], pe["2"], r["changed"]["mean"], r["changed"]["mean_pct"], r["changed"]["p99_pct"], r["changed"]["max_pct"],
            r["touched"]["mean_pct"], r["touched"]["max_pct"], r["hook"]["mean_pct"],
            ", ".join("scroll %s" % k for k in r["double_buffered_layers"]) or "-"))


if __name__ == "__main__":
    for n in sys.argv[1:] or ["coverage", "fit", "raster", "effects", "xlat"]:
        print("##", n)
        globals()[n]()
        print()
