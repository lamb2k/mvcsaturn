#!/usr/bin/env python
"""Lift the recovered 68000 functions (tools/code/lift68k.py, mem mode, native kernel, return addresses pushed: the host runner's flags) and
compile them for the SH-2 (sh-elf-gcc, -m2 -mb -ffixed-r14). Output is ROM-derived: MVC_CODE_OUT/sh2 only, never git.
usage: lift_sh2.py [--list FILE] [--opt -O2] [--jobs N] [--chunk N]
  --list FILE   hex function addresses to build (default MVC_CODE_OUT/subset.txt, else every function)
Writes MVC_CODE_OUT/sh2/{c*/o.o, dispatch.c, stubs.txt, objs.txt}. env: MVC_CODE_OUT, MVC_DUMPS, SH2_TOOLS (folder with bin/sh-elf-gcc.exe).
The generator files in tools/code are used as they are (no edits)."""
import argparse, concurrent.futures as cf, json, os, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
CODE = HERE.parents[0] / "code"
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"])
JO = pathlib.Path(os.environ["SH2_TOOLS"])
GCC = str(JO / "bin" / "sh-elf-gcc.exe")
ENV = dict(os.environ, PATH=f"{JO / 'bin'};{JO / 'sh-elf' / 'bin'};" + os.environ["PATH"], LIFT_NATIVE="1", LIFT_RET="1", LIFT_CFG="dyn")
NATIVE = {0x318, 0x3ae, 0x3e6, 0x40c, 0x454, 0x498, 0x4be, 0x4da, 0x4ec, 0x500}
S = OUT / "sh2"


# SH-2 memory access patch (the lifter's non-HOST branch dereferences 32-bit values directly; a 68000 long only needs 2-byte alignment, an SH-2 long needs 4,
# and the SH-2 raises an address error otherwise). Text substitution of the macro lines only: lifter files are not edited. Constant aligned offsets stay direct.
PATCH = [
    ("#define RAM32(o) (*(volatile u32*)(RAMB+(o)))", "#define RAM32(o) (__builtin_constant_p(o)&&!((o)&3)?*(volatile mu32*)(RAMB+(o)):MVC_RD32(RAMB+(o)))"),
    ("#define OP32(a) (*(const u32*)(OPB+((u32)(a)&0x3fffff)))", "#define OP32(a) mvc_opx32((u32)(a)&0x3fffff)"),
    ("#define OP16(a) (*(const u16*)(OPB+((u32)(a)&0x3fffff)))", "#define OP16(a) mvc_opx16((u32)(a)&0x3fffff)"),
    ("#define OP8(a) (OPB[(u32)(a)&0x3fffff])", "#define OP8(a) mvc_opx8((u32)(a)&0x3fffff)"),
    ("#define ROM32(o) (*(const u32*)(ROMB+(o)))", "#define ROM32(o) MVC_RD32(ROMB+(o))"),
    ("#define RD32(a) (*PA(volatile u32,(u32)(a)))", "#define RD32(a) MVC_RD32(PA(volatile u8,(u32)(a)))"),
    ("#define WR32(a,v) (*PA(volatile u32,(u32)(a))=(v))", "#define WR32(a,v) MVC_WR32(PA(volatile u8,(u32)(a)),(v))"),
    ("#define RAMW32(o,v) (RAM32(o)=(v))", "#define RAMW32(o,v) do{if(__builtin_constant_p(o)&&!((o)&3))*(volatile mu32*)(RAMB+(o))=(v);else MVC_WR32(RAMB+(o),(v));}while(0)"),
]
PRE = """typedef unsigned int mu32;
extern mu32 mvc_opx32(mu32),mvc_opx16(mu32),mvc_opx8(mu32);
static inline mu32 MVC_RD32(const volatile void *p){ return ((mu32)*(const volatile unsigned short*)p<<16)|*(const volatile unsigned short*)((const volatile char*)p+2); }
static inline void MVC_WR32(volatile void *p,mu32 v){ *(volatile unsigned short*)p=v>>16; *(volatile unsigned short*)((volatile char*)p+2)=v; }
"""


def patch(path):
    s = path.read_text()
    for old, new in PATCH:
        if old not in s:
            sys.exit(f"patch anchor missing in {path}: {old}")
        s = s.replace(old, new)
    k = s.index("typedef unsigned char u8;")
    s = s[:k] + PRE + s[k:]
    path.write_text(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", default=str(OUT / "subset.txt"))
    ap.add_argument("--opt", default="-O2")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--chunk", type=int, default=200)
    ap.add_argument("--close-tails", action="store_true")
    ap.add_argument("--order", default=None, help="hex function addresses in heat order (tools/build/heat.py): chunks are cut in this order so build.py puts the hot chunks in high RAM; listed functions missing from --list are ignored, listed ones missing here go last by address")
    ap.add_argument("--define", action="append", default=[])
    ap.add_argument("--islands", action="store_true", help="lifter native islands (LIFT_ISLANDS=1, saturn/game/mvc_objlist.h)")
    ap.add_argument("--groups", default=None, help="groups.json of tools/build/ovl.py (lane demand): the functions in it are demand loaded overlays; they get thunks and dispatch entries here")
    a = ap.parse_args()
    if os.environ.get("SAT_BGDIRTY"):   # lane bakebg: dirty tracked scroll cell compare (build.py --bgdirty)
        a.define.append("-DSAT_BGDIRTY")
    if os.environ.get("SAT_PALDIRTY"):  # lane tick6 (RUNTIME 71): the store sites also mark the palette page groups (lift68k.py PALD_MARK); the chunk objects are compiled here, so the define must be here
        a.define.append("-DSAT_PALDIRTY")
    if os.environ.get("SAT_PALTRAP"):   # lane palfit: the marks are 2 byte trap instructions (saturn/rt/sat_paltrap.h)
        a.define.append("-DSAT_PALTRAP")
    if a.islands:
        ENV["LIFT_ISLANDS"] = "1"
    import shutil
    if S.exists():
        shutil.rmtree(S)   # stale chunks from an earlier list would be linked by mistake
    S.mkdir(parents=True, exist_ok=True)
    if not (OUT / "split_dyn_n.json").exists():
        subprocess.run([sys.executable, "-B", os.environ["PROG_GUARD"], str(CODE / "lift68k.py"), "splitmap"], env=ENV, check=True, stdout=subprocess.DEVNULL)
    lp = pathlib.Path(a.list)
    funcs = sorted({int(x, 16) for x in lp.read_text().split()} - NATIVE) if lp.exists() else None
    cfgf = {int(x) for x in json.load(open(OUT / "cfg_dyn.json"))["funcs"]} | {int(x) for x in json.load(open(OUT / "split_dyn_n.json"))}
    ordered = None
    if a.order:
        fs0 = set(funcs)
        seen = set()
        ordered = []
        marks = set()       # "|" in the order file: a chunk boundary (heat.py writes one between tiers)
        for x in pathlib.Path(a.order).read_text().split():
            if x == "|":
                marks.add(len(ordered))
                continue
            v = int(x, 16)
            if v in fs0 and v not in seen:
                seen.add(v); ordered.append(v)
        ordered += [v for v in funcs if v not in seen]
    for it in range(12):
        if ordered:
            chunks, cur = [], []
            for k, v in enumerate(ordered):
                if (k in marks and cur) or len(cur) == a.chunk:
                    chunks.append(cur); cur = []
                cur.append(v)
            if cur:
                chunks.append(cur)
        else:
            chunks = [funcs[i:i + a.chunk] for i in range(0, len(funcs), a.chunk)]
        if it:
            shutil.rmtree(S); S.mkdir(parents=True)
        res = run_chunks(chunks, a)
        if not a.close_tails:
            break
        # Tail transfers (jumps and fall-throughs into the next function, "f_x();return;") are part of the same logical function: the MAME fetch census can miss
        # the instruction after a refetch, so a tail target that is a recovered function is added until none is left outside the list.
        fs = set(funcs)
        tails = set()
        for n in range(len(chunks)):
            tails |= {int(x, 16) for x in re.findall(r"f_([0-9a-f]+)\(\);return;", (S / f"c{n}" / "lifted_mem.c").read_text())}
        add = sorted((tails & cfgf) - fs - NATIVE)
        print("iteration", it, "functions", len(fs), "tails", len(tails), "adds", len(add), flush=True)
        if not add:
            break
        print("tail closure adds", len(add), flush=True)
        funcs = sorted(fs | set(add))
        if ordered:
            ordered = ordered + add
    bad = [r for r in res if r[1]]
    if bad:
        sys.exit(f"failed: {bad[:2]}")
    emit(funcs, chunks, a)


def run_chunks(chunks, a):
    def one(n):
        d = S / f"c{n}"
        d.mkdir(exist_ok=True)
        lst = S / f"list{n}.txt"
        lst.write_text(" ".join(f"{x:x}" for x in chunks[n]))
        r = subprocess.run([sys.executable, "-B", os.environ["PROG_GUARD"], str(CODE / "lift68k.py"), str(d), "mem", f"@{lst}"], env=ENV, capture_output=True, text=True)
        if r.returncode:
            return n, "lift " + r.stderr[-300:]
        patch(d / "lifted_mem.c")
        r = subprocess.run([GCC, "-m2", "-mb", a.opt, "-ffixed-r14", *(["-ffixed-r13"] if os.environ.get("LIFT_PACE") else []), "-fno-strict-aliasing", "-w", "-I", str(HERE.parents[1] / "saturn/rt"), "-I", str(HERE.parents[1] / "saturn/game"), "-DDISPATCH_LOG", *a.define,
                            "-c", str(d / "lifted_mem.c"), "-o", str(d / "o.o")], env=ENV, capture_output=True, text=True)
        return n, ("cc " + (r.stdout + r.stderr)[-600:]) if r.returncode else ""
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        return list(ex.map(one, range(len(chunks))))


def emit(funcs, chunks, a):
    called = set()
    for n in range(len(chunks)):
        txt = (S / f"c{n}" / "lifted_mem.c").read_text()
        called |= {int(x, 16) for x in re.findall(r"extern void f_([0-9a-f]+)\(void\);", txt)}
    ovl = json.load(open(a.groups))["groups"] if a.groups else []
    gdir = pathlib.Path(a.groups).parent / "g" if a.groups else None
    for n in range(len(ovl)):    # the overlay groups call functions too
        called |= {int(x, 16) for x in re.findall(r"extern void f_([0-9a-f]+)\(void\);", (gdir / f"c{n}" / "lifted_mem.c").read_text())}
    ofuncs = [(x, gi, off) for gi, g in enumerate(ovl) if g.get("type") != "hot" for x, off in zip(g["funcs"], g["offs"])]      # hot groups (lane place 107) hold COPIES of overlay functions: they have no thunk and no function index of their own (mvc_hot_* below)
    oset = {x for x, _, _ in ofuncs}
    fset = set(funcs)
    assert not (fset & oset), "a function is both resident and an overlay"
    stubs = sorted(x for x in called if x not in fset and x not in oset and x != 0x318)   # 0x318 is the native scheduler; the other native entries (trap bodies) stay stubs, as in the host runner
    (S / "stubs.txt").write_text(chr(10).join(f"{x:x}" for x in stubs) + chr(10))
    L = ["typedef unsigned int u32;extern void f_unhandled(u32);"]
    L += [f"void f_{x:x}(void){{f_unhandled(0x{x:x});}}" for x in stubs]
    if ofuncs:   # demand loaded overlays: f_x is a thunk, mvc_ovl_call (rt.c) loads the group if it is not in a slot and calls offset `off` of it
        L.append("extern void mvc_ovl_call(u32);")
        if os.environ.get("MVC_THUNK4", "1") == "1":
            # lane codetier (RUNTIME 79): 4 byte thunks. f_x is `bra stub; mov #j,r4`: a cluster of 128 thunks shares one stub that adds the cluster base to r4 and jumps to mvc_ovl_call, so every
            # thunk is 4 bytes instead of 16 (the C thunk is a literal pool load, a jump and the index: 16 bytes with the pool; 4,506 of them were 72 KB of cart code). bra and jmp leave PR alone,
            # so the tail call test of mvc_ovl_call (PR == mvc_ovl_callit_ret) is the same. r0, r1 and r4 are call clobbered. MVC_THUNK4=0 gives the C thunks back.
            asm = ['.text']
            for c in range(0, len(ofuncs), 128):
                part = ofuncs[c:c + 128]
                asm.append('.align 2')
                for j, (x, _, _) in enumerate(part):
                    asm += [f'.global _f_{x:x}', f'.type _f_{x:x},@function', f'_f_{x:x}:', f'	bra _mvc_thk{c}', f'	mov #{j - 64},r4', f'.size _f_{x:x},4']
                asm += ['.align 2', f'_mvc_thk{c}:', f'	mov.w .Lthb{c},r0', '	add r0,r4', f'	mov.l .Lthc{c},r1', '	jmp @r1', '	nop', '.align 2', f'.Lthb{c}:', f'	.short {c + 64}', '.align 2', f'.Lthc{c}:', '	.long _mvc_ovl_call', f'.size _mvc_thk{c},.-_mvc_thk{c}', f'.type _mvc_thk{c},@function']
            L.append('__asm__(' + chr(10).join('"' + ln.replace('"', '') + '\\n"' for ln in asm) + ');')
        else:
            L += [f"void f_{x:x}(void){{mvc_ovl_call({k});}}" for k, (x, _, _) in enumerate(ofuncs)]
        # lane palfit (docs/notes/lanes/85-palfit.md): the overlay function table as two u16 arrays, 2 bytes an overlay function and 2 for each group in place of 4 for each function (4,506 functions, 480 groups: 18,024 bytes to 9,972,
        # 2 pages of cart code). The functions of a group are consecutive (the list is made group by group), so the group of function k is the last group whose first function index is k or less (rt.c ovl_grp).
        # MVC_OVL_FN4=1 gives the old table.
        if os.environ.get("MVC_OVL_FN4") == "1":
            L.append("const struct{unsigned short g,off;} mvc_ovl_fn[]={" + ",".join(f"{{{gi},{off}}}" for _, gi, off in ofuncs) + "};")
        else:
            gs = [gi for _, gi, _ in ofuncs]
            assert gs == sorted(gs), "overlay functions are not listed group by group"
            gst = [0] * (len(ovl) + 1)
            for gi in gs:
                gst[gi + 1] += 1
            for i in range(len(ovl)):
                gst[i + 1] += gst[i]
            assert all(x < 65536 for x in gst) and all(off < 65536 for _, _, off in ofuncs)
            L.append("const unsigned short mvc_ovl_off[]={" + ",".join(str(off) for _, _, off in ofuncs) + "};")
            L.append("const unsigned short mvc_ovl_gst[]={" + ",".join(str(x) for x in gst) + "};")
        L.append(f"const u32 mvc_ovl_nfn={len(ofuncs)};const u32 mvc_ovl_ng={len(ovl)};")
        L.append("const unsigned short mvc_ovl_gneed16[]={" + ",".join(str(-(-int(g.get("need", g["cls"] * 1024)) // 16)) for g in ovl) + "};")
        L.append("const unsigned char mvc_ovl_gkind[]={" + ",".join(str(g.get("kind", 2)) for g in ovl) + "};")
        chg = [[0xffff] * 32 for _ in range(2)]     # per match code (lane matchcode): the groups of a character's own code, character code >> 1 -> group (two parts at most)
        for gi, g in enumerate(ovl):
            if g.get("type") == "char" and g.get("char") is not None:
                c = int(g["char"]) >> 1
                pt = 0 if chg[0][c] == 0xffff else 1
                assert chg[pt][c] == 0xffff, f"character {g['char']} has more than two preloaded groups"
                chg[pt][c] = gi
        fidx = {y: k for k, (y, _, _) in enumerate(ofuncs)}
        hot = sorted((fidx[x], gi, off) for gi, g in enumerate(ovl) if g.get("type") == "hot" for x, off in zip(g["funcs"], g["offs"]))
        hotg = [0xffff] * 32
        for gi, g in enumerate(ovl):
            if g.get("type") == "hot":
                assert hotg[int(g["char"]) >> 1] == 0xffff, f"character {g['char']} has two hot groups"
                hotg[int(g["char"]) >> 1] = gi
        if hot:
            L.append("const unsigned short mvc_hot_k[]={" + ",".join(str(k) for k, _, _ in hot) + "};")
            L.append("const unsigned short mvc_hot_g[]={" + ",".join(str(gi) for _, gi, _ in hot) + "};")
            L.append("const unsigned short mvc_hot_off[]={" + ",".join(str(off) for _, _, off in hot) + "};")
            L.append(f"const u32 mvc_hot_n={len(hot)};")
            L.append("const unsigned short mvc_ovl_hotg[32]={" + ",".join(str(x) for x in hotg) + "};")
        L.append("const unsigned short mvc_ovl_chg[2][32]={" + ",".join("{" + ",".join(str(x) for x in row) + "}" for row in chg) + "};")
        if os.environ.get("MVC_OVL_FA"):     # lane codetier (RUNTIME 79): nothing reads this table (4 bytes an overlay function, 18,024 bytes of cart code = 4.4 pages); kept only for a debug build
            L.append("const u32 mvc_ovl_fa[]={" + ",".join(f"0x{x:x}" for x, _, _ in ofuncs) + "};")
    L.append("typedef void (*VF)(void);")
    allf = sorted(fset | oset)
    L += [f"extern void f_{x:x}(void);" for x in allf]
    # lane palfit (docs/notes/lanes/85-palfit.md): the dispatch table in three arrays, 6 bytes an entry in place of 8 (6,523 entries: 52,184 bytes of cart code to 39,138). The 68000 addresses are even and under 4 MB: the entry is found
    # by the low 16 bits inside the 64 KB block of its address (mvc_dtab_blk[b] to mvc_dtab_blk[b + 1], 65 starts), the same entries in the same order as before, so a lookup returns what the binary search over {a, f} returned. MVC_DTAB8=1 gives the old table.
    if os.environ.get("MVC_DTAB8") == "1":
        L.append("const struct{u32 a;VF f;} mvc_dtab[]={" + ",".join(f"{{0x{x:x},f_{x:x}}}" for x in allf) + "};")
        L.append(f"const u32 mvc_dtab_n={len(allf)};")
    else:
        assert all(x < 0x400000 for x in allf) and allf == sorted(allf), "dispatch table: a 68000 function address is not under 4 MB or the list is not sorted"
        starts = [0] * 65
        for x in allf:
            starts[(x >> 16) + 1] += 1
        for b in range(64):
            starts[b + 1] += starts[b]
        L.append("const unsigned short mvc_dtab_blk[65]={" + ",".join(str(s) for s in starts) + "};")
        L.append("const unsigned short mvc_dtab_lo[]={" + ",".join(f"0x{x & 0xffff:x}" for x in allf) + "};")
        L.append("const VF mvc_dtab_f[]={" + ",".join(f"f_{x:x}" for x in allf) + "};")
        L.append(f"const u32 mvc_dtab_n={len(allf)};")
    (S / "dispatch.c").write_text(chr(10).join(L) + chr(10))
    r = subprocess.run([GCC, "-m2", "-mb", a.opt, "-ffixed-r14", "-w", "-c", str(S / "dispatch.c"), "-o", str(S / "dispatch.o")], env=ENV, capture_output=True, text=True)
    if r.returncode:
        sys.exit("dispatch: " + r.stderr[-500:])
    objs = [str(S / f"c{n}" / "o.o") for n in range(len(chunks))] + [str(S / "dispatch.o")]
    (S / "objs.txt").write_text(chr(10).join(objs) + chr(10))
    print("lifted", len(funcs), "functions,", len(chunks), "chunks, stubs", len(stubs), "overlay functions", len(ofuncs))


if __name__ == "__main__":
    main()
