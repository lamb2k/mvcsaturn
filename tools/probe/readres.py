#!/usr/bin/env python3
"""Decode the probe's results block (saturn/probe, 0x060F0000) into tables. Input: a dump of the block (yaba_run.py --out) or a live MCP port.
usage: readres.py results.bin [--json out.json] [--tier EMULATOR]
Block: u32 magic 'MVCP', version, build, n, 4 pad words, then n pairs (id, value), big endian. Ids: saturn/probe/ids.h and PROBE-1.md."""
import argparse, json, pathlib, re, struct, sys

REPO = pathlib.Path(__file__).resolve().parents[2]


def load(path):
    b = pathlib.Path(path).read_bytes()
    magic, ver, build, n = struct.unpack(">4I", b[:16])
    if magic != 0x4D564350:
        raise SystemExit("not a probe block")
    d = {}
    for i in range(n):
        k, v = struct.unpack(">2I", b[32 + 8 * i:40 + 8 * i])
        d[k] = v
    return build, d


def cases():
    src = (REPO / "saturn/probe/vdp1.c").read_text()
    return re.findall(r'\{ "([^"]+)",\s*(\d+), (\d), (\d), (\d+) \}', src)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--json"); ap.add_argument("--tier", default="EMULATOR")
    a = ap.parse_args()
    build, d = load(a.file)
    clock = d.get(3, 28636360)
    out = {"tier": a.tier, "build": build, "frt_ticks_per_120_vbl": d.get(8), "vdp1": [], "tiles": [], "copy": {}, "place": {}}
    vbl_hz = 120 * clock / 128 / d[8] if d.get(8) else None
    out["vblank_hz_from_frt"] = round(vbl_hz, 3) if vbl_hz else None
    print(f"{a.tier} build {build}  FRT ticks per 120 vblanks {d.get(8)} -> {out['vblank_hz_from_frt']} Hz  stage {d.get(5)}  dma ok {d.get(7)}  cart {d.get(0x3F10)} id {d.get(0x3F11, 0):#x}")
    print("\nVDP1 (case, cmds, draw us mean/min/max, pictures per 120 vbl, fps, CPU build cycles per cmd)")
    for c, (name, n, mode, ch, cells) in enumerate(cases()):
        b = 0x1000 + 16 * c
        r = {"case": name, "cmds": d.get(b), "us_mean": d.get(b + 1), "us_max": d.get(b + 2), "us_min": d.get(b + 3), "pictures": d.get(b + 4), "vblanks": d.get(b + 5),
             "fps": d.get(b + 6, 0) / 100, "build_cyc_per_cmd": d.get(b + 7)}
        out["vdp1"].append(r)
        print(f"  {name:13s} {r['cmds']:4d}  {r['us_mean']:6d} {r['us_min']:6d} {r['us_max']:6d}  {r['pictures']:4d}/{r['vblanks']:4d}  {r['fps']:6.2f}  {r['build_cyc_per_cmd']}")
    print("\nTiles: codec unit set  cycles/tile (high RAM, cart cached, cart through), bytes, ok, decode+copy to VDP1")
    # entry list is in pdata order: per set: raw, then (lz4,defl) x units, then row
    cn = {0: "copy", 1: "lz4", 2: "defl", 3: "row"}
    order = []
    for s in range(3):
        order.append((0, 16, s))
        for u in (1, 4, 16):
            order += [(1, u, s), (2, u, s)]
        order.append((3, 1, s))
    sn = ["mix", "flat", "detail"]
    for e, (codec, unit, s) in enumerate(order):
        b = 0x2000 + 8 * e
        r = {"codec": cn[codec], "unit": unit, "set": sn[s], "hw": d.get(b), "cart_cached": d.get(b + 1), "cart_through": d.get(b + 2), "bytes": d.get(b + 3), "ok": d.get(b + 4), "to_vdp1": d.get(b + 5)}
        r["ratio"] = round(r["bytes"] / 16384, 3)
        out["tiles"].append(r)
        print(f"  {sn[s]:6s} {cn[codec]:4s} {unit:2d}  {r['hw']:7d} {r['cart_cached']:7d} {r['cart_through']:7d}  {r['bytes']:6d} ({r['ratio']:.3f}) ok {r['ok']}  +copy {r['to_vdp1']}")
    names = {0x2F01: "cpu copy high->VDP1", 0x2F02: "cpu copy cart cached->VDP1", 0x2F03: "cpu copy cart through->VDP1", 0x2F04: "cpu copy high->high",
             0x2F05: "dma batch high->VDP1", 0x2F06: "dma batch cart->VDP1", 0x2F07: "dma single tile high->VDP1"}
    print("\nCopy baselines, cycles per 128 byte tile")
    for k, nme in names.items():
        out["copy"][nme] = d.get(k); print(f"  {nme:30s} {d.get(k)}")
    print("\nPlacement, cycles per op (code: per instruction; data: per long read); C cached, T cache through; abus 0 = BIOS timing, 1 = AvP timing")
    kn = ["tight loop", "cold code 8K", "seq 1K x200", "seq 64K x4", "line 64K x8"]
    rn = ["high", "low", "cart"]
    for abus in (0, 1):
        for k in range(5):
            row = {}
            for r in range(3):
                if abus and r != 2:
                    continue
                for t in range(2):
                    v = d.get(0x3000 + 0x100 * abus + 0x10 * k + 2 * r + t)
                    row[f"{rn[r]}_{'T' if t else 'C'}"] = None if v is None else (None if v == 0xFFFFFFFF else v / 100)
            out["place"][f"{kn[k]}{' abus1' if abus else ''}"] = row
            print(f"  {kn[k]:14s}{' abus1' if abus else '      '} " + "  ".join(f"{kk}={vv}" for kk, vv in row.items()))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1))


main()
