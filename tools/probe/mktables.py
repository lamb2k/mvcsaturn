#!/usr/bin/env python3
"""Markdown tables for docs/notes/PROBE-1.md from readres.py --json output and the CPU model output.
usage: mktables.py results.json [model_out.json]"""
import json, sys

d = json.load(open(sys.argv[1]))
m = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
tier = d["tier"]
print(f"### VDP1 draw ({tier}, Yaba VDP1 timing is not hardware accurate)\n")
print("| Case | Cmds | Draw end us mean / min / max | Pictures per 120 vblanks | FPS | CPU build cycles per cmd |")
print("|---|---|---|---|---|---|")
for r in d["vdp1"]:
    if r["pictures"]:
        print(f"| {r['case']} | {r['cmds']} | {r['us_mean']} / {r['us_min']} / {r['us_max']} | {r['pictures']} of {r['vblanks']} | {r['fps']:.2f} | {r['build_cyc_per_cmd']} |")
    else:
        print(f"| {r['case']} | {r['cmds']} | no draw finished in {r['vblanks']} vblanks | 0 | 0 | {r['build_cyc_per_cmd']} |")
print(f"\n### Tile decode ({tier} cycles per 128 byte tile, SH-2 at the NTSC master clock; to buffer in high RAM)\n")
print("| Set | Codec | Unit (tiles) | Size vs raw | Source high RAM | Source cart cached | Source cart through | Decode + copy to VDP1 | " + ("Model (flat RAM) |" if m else ""))
print("|---|---|---|---|---|---|---|---|" + ("---|" if m else ""))
sets = {"mix": 0, "flat": 1, "detail": 2}
cn = {"copy": 0, "lz4": 1, "defl": 2, "row": 3}
for i, r in enumerate(d["tiles"]):
    mm = ""
    if m:
        e = m["entries"][i]
        mm = f" {e['cycles_per_tile']:.0f} |"
    print(f"| {r['set']} | {r['codec']} | {r['unit']} | {r['ratio']:.3f} | {r['hw']} | {r['cart_cached']} | {r['cart_through']} | {r['to_vdp1']} |{mm}")
print("\n### Copy baselines\n")
for k, v in d["copy"].items():
    print(f"- {k}: {v} cycles per tile")
print("\n### Placement (cycles per op)\n")
print("| Kernel | high C | high T | low C | low T | cart C | cart T |")
print("|---|---|---|---|---|---|---|")
for k, row in d["place"].items():
    if "abus1" in k:
        continue
    print(f"| {k} | " + " | ".join(str(row.get(c)) for c in ("high_C", "high_T", "low_C", "low_T", "cart_C", "cart_T")) + " |")
print("\nCart timing as AvP sets it (ASR0 0x23301FF0, AREF 0x13):\n")
for k, row in d["place"].items():
    if "abus1" in k:
        print(f"- {k}: cart C {row.get('cart_C')}, cart T {row.get('cart_T')}")
