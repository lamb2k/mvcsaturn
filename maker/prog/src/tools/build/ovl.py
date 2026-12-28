#!/usr/bin/env python3
"""Demand loaded code overlays (lane demand, 2026-11-16): the functions that are not in the resident list are lifted into groups, loaded from the disc when first called.

Why: the closed function list (3,584) does not fit the memory, the list the 25 routes reach (2,539) does, but a run that leaves the golden path calls a function outside it and the runtime
stops (E1) or, in a discovery build, skips the call. The overlay groups close that without keeping them resident.

Design (docs/notes/RUNTIME.md section 30):
  * group: functions of the overlay list sorted by address, cut at GMAX bytes of SH-2 code (compiled size), lifted and compiled as ONE object per group (the lifter output is independent of the list:
    flag hand-over sets and tails come from cfg_dyn.json / flagin_dyn_n.json, so an overlay function and a resident one agree on every interface).
  * the resident image has, for every overlay function x, a thunk f_x(void) { mvc_ovl_call(k); } (tools/build/lift_sh2.py emit), a table {group, offset} and the dispatch table entry for x.
  * the group object's own functions are renamed f_x -> g_x (objcopy); a call to a function of another group or of the resident part stays f_z and so reaches the resident thunk or function.
  * link: each group is linked twice with the resident symbols (ld --just-symbols=rt.elf), at LINK1 and LINK1 + 0x01000000; the bytes that differ are the 32 bit absolute addresses inside the blob:
    they are the relocations (positions, all 4 aligned). Anything else that differs (a pc-relative reference to a resident symbol) stops the build.
  * file OVnn.BIN = code image (linked at LINK1, the first cart slot) + u16 relocation positions + u32 footer (u16 code bytes, u16 reloc count). The runtime adds (slot address - LINK1) at each position.
usage (build.py calls these):  ovl.py prep   --list overlay.txt --out DIR [--opt -Os] [--gmax 12288]
                               ovl.py link   --out DIR --elf rt.elf --disc DISC --link1 0x02400000
env: MVC_CODE_OUT, MVC_DUMPS, SH2_TOOLS (as lift_sh2.py; the lifter env switches LIFT_FAST, LIFT_CCMASK, LIFT_ISLANDS, LIFT_ROMSITES must be the resident build's)."""
import argparse, json, os, pathlib, re, subprocess, sys, concurrent.futures as cf

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lift_sh2 as L   # noqa: E402  (reads env at import, like build.py's lift step)
import opxlib          # noqa: E402

JO = pathlib.Path(os.environ["SH2_TOOLS"])
BIN = JO / "bin"
NM = str(JO / "sh-elf" / "bin" / "nm.exe")
OBJCOPY = str(BIN / "sh-elf-objcopy.exe")
GCC = str(BIN / "sh-elf-gcc.exe")
ENV = dict(os.environ, PATH=f"{BIN};{JO / 'sh-elf' / 'bin'};" + os.environ["PATH"])


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=ENV, **kw)
    if r.returncode:
        sys.exit(f"FAILED {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def nm_funcs(o):
    """{f_xxx: value} of the functions defined in object o, and the total size of its code and data sections"""
    d, tot = {}, 0
    for l in run([NM, "-S", o]).splitlines():
        w = l.split()
        if len(w) == 4 and w[2] in "TtRrDd":
            tot += int(w[1], 16)
        if len(w) == 4 and w[2] == "T" and re.fullmatch(r"_?f_[0-9a-f]+", w[3]):
            d[w[3].lstrip("_")] = (int(w[0], 16), int(w[1], 16))
    return d, tot


def lift_group_chunks(chunks, outdir, opt):
    L.S = outdir
    outdir.mkdir(parents=True, exist_ok=True)
    ns = argparse.Namespace(opt=opt, define=(["-DROMFINE"] if os.environ.get("LIFT_ROMSITES") else []) + (["-DROMGUARD"] if os.environ.get("ROMGUARD") else []) + (["-DROMDEMAND"] if os.environ.get("ROMDEMAND") else []) + (["-DMVC_RFP_EXT"] if os.environ.get("MVC_RFP_EXT") else []) + (["-DSAT_BGDIRTY"] if os.environ.get("SAT_BGDIRTY") else []) + (["-DSAT_PALDIRTY"] if os.environ.get("SAT_PALDIRTY") else []) + (["-DSAT_PALTRAP"] if os.environ.get("SAT_PALTRAP") else []), jobs=6)
    res = L.run_chunks(chunks, ns)
    bad = [r for r in res if r[1]]
    if bad:
        sys.exit(f"overlay lift/compile failed: {bad[:2]}")


def prep(a):
    if a.islands:
        L.ENV["LIFT_ISLANDS"] = "1"
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.spec:
        return prep_spec(a)
    funcs = sorted({int(x, 16) for x in pathlib.Path(a.list).read_text().split()} - L.NATIVE)
    sig = json.load(open(a.sig)) if a.sig else {}       # {addr hex: signature}: functions with the same signature (the routes that use them) are cut into the same groups, so a route loads few groups
    # 1. size pass: chunks of 25, compiled; per-function size = its symbol size scaled to the object's whole size (rodata, literal pools)
    chunks = [funcs[i:i + 25] for i in range(0, len(funcs), 25)]
    sdir = out / "size"
    lift_group_chunks(chunks, sdir, a.opt)
    size = {}
    for n, ch in enumerate(chunks):
        d, tot = nm_funcs(sdir / f"c{n}" / "o.o")
        ssum = sum(v[1] for v in d.values()) or 1
        for x in ch:
            k = f"f_{x:x}"
            size[x] = d[k][1] * tot / ssum if k in d else 64
    # 2. groups: address order, cut at gmax
    groups, cur, acc = [], [], 0.0
    for x in sorted(funcs, key=lambda x: (sig.get(f"{x:x}", "~"), x)):
        if cur and acc + size[x] > a.gmax:
            groups.append(cur); cur, acc = [], 0.0
        cur.append(x); acc += size[x]
    if cur:
        groups.append(cur)
    finish_prep(a, out, groups, size, [{} for _ in groups])


def finish_prep(a, out, groups, size, meta):
    """lift and compile each group as one object, rename its own functions f_x -> g_x, write groups.json. meta: per group {name, type, char, kind}"""
    gdir = out / "g"
    lift_group_chunks(groups, gdir, a.opt)
    ops = (pathlib.Path(os.environ["MVC_DUMPS"]) / "ops.bin").read_bytes() if a.opx else None
    if a.opx:
        cfgt = json.load(open(pathlib.Path(os.environ["MVC_CODE_OUT"]) / "cfg_dyn.json"))["tables"]
        census = opxlib.census_ranges(a.opx_census.split(",")) if a.opx_census else None
        starts_all = sorted({x for g_ in groups for x in g_} | {int(x) for x in json.load(open(pathlib.Path(os.environ["MVC_CODE_OUT"]) / "cfg_dyn.json"))["funcs"]} | {int(x) for x in json.load(open(pathlib.Path(os.environ["MVC_CODE_OUT"]) / "split_dyn_n.json"))})
    G = []
    for n, g in enumerate(groups):
        o = gdir / f"c{n}" / "o.o"
        d, tot = nm_funcs(o)
        miss = [x for x in g if f"f_{x:x}" not in d]
        if miss:
            sys.exit(f"group {n}: functions missing in the object: {miss[:3]}")
        (gdir / f"c{n}" / "ren.txt").write_text("".join(f"_f_{x:x} _g_{x:x}\n" for x in g))
        run([OBJCOPY, f"--redefine-syms={gdir / f'c{n}' / 'ren.txt'}", o, gdir / f"c{n}" / "g.o"])
        ob = 0
        if a.opx:     # the group's own jump table bytes (opxlib.py): the ranges its OP sites claim
            sites = opxlib.sites_of([gdir / f"c{n}" / "lifted_mem.c"])
            rng = opxlib.split_ranges(opxlib.all_ranges(cfgt, census, a.opx_pad, [sites]), starts_all)
            idx = opxlib.owned(rng, sites, set(g))
            blob = opxlib.blob(opxlib.merge([(rng[k][0], rng[k][1]) for k in sorted(idx)]), ops) if idx else b""
            (gdir / f"c{n}" / "opx.bin").write_bytes(blob)
            ob = len(blob)
        need = -(-(tot + tot // 32 + 64 + 8 + ob + 16) // 16) * 16     # file estimate: code, relocation positions (about one in 64 bytes of code), range list, footer; checked at link time
        cls = max(16, -(-need // 16384) * 16)
        if need > 65535 + 4096 or tot > 0xfff0:
            sys.exit(f"group {n}: object {tot} bytes does not fit a 64 KB group")
        e = {"funcs": g, "offs": [d[f"f_{x:x}"][0] for x in g], "est": int(sum(size[x] for x in g)), "obj": tot, "cls": cls, "need": need, "opx": ob}
        e.update(meta[n])
        if a.win_kb and e.get("kind") == 1 and need > a.win_kb * 1024:
            e["kind"] = 0
        G.append(e)
    json.dump({"groups": G, "gmax": a.gmax}, open(out / "groups.json", "w"))
    print(f"slot classes: {sum(1 for g in G if g['cls'] <= 16)} groups of 16 KB, {sum(1 for g in G if 16 < g['cls'] <= 32)} of 32 KB, {sum(1 for g in G if g['cls'] > 32)} larger")
    print(f"overlay groups: {len(G)}, functions {sum(len(g) for g in groups)}, est bytes {sum(g['est'] for g in G)}, object bytes {sum(g['obj'] for g in G)}, largest object {max(g['obj'] for g in G)}, range lists {sum(g['opx'] for g in G)} bytes")


def prep_spec(a):
    """groups from a spec (tools/build/matchgroups.py): {"groups": [{"name", "type": char|mode|tail|shared, "char", "funcs": [hex]}]}; a group whose compiled size passes --max-obj is cut in address order into parts"""
    spec = json.load(open(a.spec))
    out = pathlib.Path(a.out)
    size = {int(k, 16): v[1] for k, v in json.load(open(a.sizes)).items()}     # {hex: [symbol bytes, scaled bytes]}: the size pass of tools/build/sizes (matchgroups.py --sizes)
    groups, meta = [], []
    kinds = {"char": 0, "mode": 0, "tail": 1, "shared": 1, "rare": 1, "hot": 3}      # hot (lane place 107): copies of a fighter's hottest functions, run from the high RAM hot pool (kind 3)
    for gd in spec["groups"]:
        fs = sorted({int(x, 16) for x in gd["funcs"]} - L.NATIVE)
        if not fs:
            continue
        tot = sum(size.get(x, 64) for x in fs)
        k = max(1, -(-tot // a.max_obj))
        parts, cur, acc = [], [], 0
        for x in fs:
            if cur and len(parts) < k - 1 and acc >= tot / k:
                parts.append(cur); cur, acc = [], 0
            cur.append(x); acc += size.get(x, 64)
        parts.append(cur)
        for i, pf in enumerate(parts):
            groups.append(pf)
            meta.append({"name": gd["name"] + (f".{i}" if k > 1 else ""), "type": gd["type"], "char": gd.get("char"), "kind": kinds[gd["type"]]})
    finish_prep(a, out, groups, size, meta)


LDS = """SECTIONS {{
    .ovl {base:#x} : {{ *(.text) *(.text.*) *(.rodata) *(.rodata.*) *(.data) *(.data.*) }}
    /DISCARD/ : {{ *(.eh_frame*) *(.comment) }}
}}
"""


def link_one(a, n, g, base):
    out = pathlib.Path(a.out)
    d = out / "g" / f"c{n}"
    if a.scratch:
        from scratch import overlay
        with overlay(a.scratch, n, base) as folder:
            return link_image(a, n, g, base, folder, d / "g.o")
    return link_image(a, n, g, base, d, d / "g.o")


def link_image(a, n, g, base, d, obj):
    lds = d / f"b{base:x}.ld"
    lds.write_text(LDS.format(base=base))
    elf = d / f"b{base:x}.elf"
    run([GCC, "-m2", "-mb", "-nostartfiles", "-nostdlib", "-T", lds, obj, f"-Wl,--just-symbols={a.elf}", "-lgcc", "-o", elf])
    img = d / f"b{base:x}.bin"
    run([OBJCOPY, "-O", "binary", "-j", ".ovl", elf, img])
    # check the layout the resident thunk table assumes: every own function at base + the object's offset
    syms = {l.split()[2]: int(l.split()[0], 16) for l in run([NM, elf]).splitlines() if len(l.split()) == 3}
    for x, o in zip(g["funcs"], g["offs"]):
        if syms.get(f"_g_{x:x}") != base + o:
            sys.exit(f"group {n}: g_{x:x} at {syms.get(f'_g_{x:x}')} expected {base + o:#x}")
    return img.read_bytes()


def link(a):
    out = pathlib.Path(a.out)
    G = json.load(open(out / "groups.json"))["groups"]
    disc = pathlib.Path(a.disc)
    for old in list(disc.glob("OV[0-9][0-9].BIN")) + list(disc.glob("OVL.BIN")):
        old.unlink()
    files = []
    link1, link2 = a.link1, a.link1 + 0x01000000
    stats, worst = [], 0
    for n, g in enumerate(G):
        i1, i2 = link_one(a, n, g, link1), link_one(a, n, g, link2)
        if len(i1) != len(i2):
            sys.exit(f"group {n}: image sizes differ {len(i1)} {len(i2)}")
        i1 = i1 + bytes((-len(i1)) % 4)
        i2 = i2 + bytes(len(i2) and (-len(i2)) % 4)
        rel = []
        k = 0
        while k < len(i1):
            if i1[k] != i2[k]:
                p = k
                if p % 4:
                    sys.exit(f"group {n}: relocation at unaligned offset {p:#x}")
                v1 = int.from_bytes(i1[p:p + 4], "big"); v2 = int.from_bytes(i2[p:p + 4], "big")
                if v2 != v1 + 0x01000000 or not (link1 <= v1 <= link1 + len(i1)):
                    sys.exit(f"group {n}: byte {p:#x} differs but is no address inside the blob ({v1:#x} {v2:#x}): a pc-relative reference to a resident symbol?")
                rel.append(p)
                k = p + 4
            else:
                k += 1
        if len(i1) > 0xffff or len(rel) > 0xffff:
            sys.exit(f"group {n}: too large ({len(i1)} bytes, {len(rel)} relocations)")
        nrel = len(rel)
        blobf = out / "g" / f"c{n}" / "opx.bin"
        blob = blobf.read_bytes() if blobf.exists() else b""
        body = i1 + b"".join(r.to_bytes(2, "big") for r in rel)
        body += bytes((-len(body)) % 4)
        oo = len(body) if blob else 0
        fb = body + blob + bytes((-len(blob)) % 4) + len(i1).to_bytes(2, "big") + nrel.to_bytes(2, "big") + oo.to_bytes(4, "big")
        if len(fb) > g.get("need", g["cls"] * 1024):
            sys.exit(f"group {n}: file {len(fb)} bytes does not fit its estimate of {g.get('need', g['cls'] * 1024)}")
        files.append(fb)
        stats.append((len(i1), len(rel), len(fb)))
        worst = max(worst, len(fb))
    # OVL.BIN: sectors 0 and 1 = header (u32 'OVLE', u32 n, n x {u32 first sector, u32 bytes}), then the groups, each starting on a sector. One file (the Saturn CD block's directory reader hangs with about 100 root
    # entries, found by bisection in Yaba: 93 entries boot, 113 hang), read with GFS_Seek (loader API [3]).
    assert 8 + 8 * len(files) <= 4096
    hdr, body, sec = b"OVLE" + len(files).to_bytes(4, "big"), b"", 2
    for fb in files:
        hdr += sec.to_bytes(4, "big") + len(fb).to_bytes(4, "big")
        ns = -(-len(fb) // 2048)
        body += fb + bytes(ns * 2048 - len(fb))
        sec += ns
    (disc / "OVL.BIN").write_bytes(hdr + bytes(4096 - len(hdr)) + body)
    with ((a.scratch or out) / "link.json").open("w") as report:
        json.dump({"groups": len(G), "code": sum(s[0] for s in stats), "files": sum(s[2] for s in stats), "largest_file": worst, "reloc": sum(s[1] for s in stats)}, report)
    print(f"overlay file OVL.BIN: {len(G)} groups, code {sum(s[0] for s in stats)} bytes, relocations {sum(s[1] for s in stats)}, files {sum(s[2] for s in stats)} bytes, largest {worst}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prep")
    p.add_argument("--list", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--opt", default="-Os")
    p.add_argument("--gmax", type=int, default=12288)
    p.add_argument("--islands", action="store_true")
    p.add_argument("--spec", default=None, help="groups spec json (tools/build/matchgroups.py): fixed groups by owner instead of the signature cut")
    p.add_argument("--sizes", default=None, help="json {hex: [symbol bytes, scaled bytes]} per function (spec mode: where to cut a group that is too big)")
    p.add_argument("--max-obj", type=int, default=56000, help="spec mode: compiled bytes at which a group is cut into parts")
    p.add_argument("--opx", action="store_true", help="every group carries its own opcode view table bytes (opxlib.py)")
    p.add_argument("--opx-census", default=None)
    p.add_argument("--opx-pad", type=int, default=128)
    p.add_argument("--win-kb", type=int, default=0, help="biggest window slot in KB: a tail, shared or rare group that does not fit it (one huge function) runs from a region slot (kind 0)")
    p.add_argument("--sig", default=None, help="json {function address hex: signature string}: group by signature first, address second (usage.py writes it from the host overlay model's per route function use)")
    q = sp.add_parser("link")
    q.add_argument("--scratch", type=pathlib.Path)
    q.add_argument("--out", required=True)
    q.add_argument("--elf", required=True)
    q.add_argument("--disc", required=True)
    q.add_argument("--link1", type=lambda x: int(x, 0), required=True)
    a = ap.parse_args()
    {"prep": prep, "link": link}[a.cmd](a)


if __name__ == "__main__":
    main()
