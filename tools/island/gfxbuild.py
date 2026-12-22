#!/usr/bin/env python
"""Cycle model of the graphics RAM set-up functions with and without the loop islands of saturn/game/mvc_gfxloops.h (lane speed; MODELLED, SH-2 interpreter, flat RAM, derived from build.py).
Lifts the set-up functions of FNS twice (islands off / on), compiles both for the SH-2 as the image does (lift_sh2.py's memory patch, -m2 -mb -ffixed-r14), links each with drv_gl.c and stubs,
builds the host harness gfxcycles.c against the Yabause interpreter source (pinned, fetched under the work folder, not vendored) and runs fixed inputs.
usage: gfxbuild.py    env: MVC_CODE_OUT MVC_WORK SH2_TOOLS YABAUSE (yabause checkout, default MVC_WORK/../interp/yabause)  [OPT=-Os]
Output: MVC_WORK/island/{plain,isl}.elf, cases.csv, summary on stdout."""
import os, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"]); W = pathlib.Path(os.environ["MVC_WORK"]) / "island"
JO = pathlib.Path(os.environ["SH2_TOOLS"]); BIN = JO / "bin"
YAB = pathlib.Path(os.environ.get("YABAUSE", pathlib.Path(os.environ["MVC_WORK"]).parent / "interp" / "yabause"))
OPT = os.environ.get("OPT", "-Os")
FNS = "9d06 9f12 3e54 3df0 1254 1274 12c2 137e a2aa 11c2"
ENV = dict(os.environ, PATH=f"{BIN};{JO / 'sh-elf' / 'bin'};" + os.environ["PATH"], LIFT_NATIVE="1", LIFT_RET="1", LIFT_CFG="dyn")
sys.path.insert(0, str(REPO / "tools" / "build"))
import lift_sh2  # noqa: E402
W.mkdir(parents=True, exist_ok=True)
def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode: sys.exit(f"FAILED {' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}")
    return r.stdout
for name, isl in (("plain", "0"), ("isl", "1")):
    d = W / name; d.mkdir(exist_ok=True)
    (d / "list.txt").write_text(FNS)
    run([sys.executable, "-I", REPO / "tools/code/lift68k.py", d, "mem", f"@{d / 'list.txt'}"], env=dict(ENV, LIFT_ISLANDS=isl, LIFT_FAST="a6,a7", LIFT_CCMASK="1"))
    lift_sh2.patch(d / "lifted_mem.c")
    txt = (d / "lifted_mem.c").read_text()
    calls = sorted(set(re.findall(r"extern void f_([0-9a-f]+)\(void\);", txt)))
    (d / "stubs.c").write_text("".join(f"void f_{c}(void){{}}\n" for c in calls))
    F = ["-m2", "-mb", OPT, "-ffixed-r14", "-fno-strict-aliasing", "-w", "-I", REPO / "saturn/rt", "-I", REPO / "saturn/game"]
    run([BIN / "sh-elf-gcc.exe", *F, "-c", d / "lifted_mem.c", "-o", d / "l.o"], env=ENV)
    run([BIN / "sh-elf-gcc.exe", *F, "-c", HERE / "drv_gl.c", "-o", d / "drv.o"], env=ENV)
    run([BIN / "sh-elf-gcc.exe", *F, "-c", d / "stubs.c", "-o", d / "stubs.o"], env=ENV)
    L = ["-nostdlib", "-nostartfiles", "-Wl,--section-start=.text=0x06010000", "-Wl,--section-start=.data=0x06200000", "-Wl,--section-start=.bss=0x06300000", "-Wl,-e,_drv_run",
         "-Wl,--unresolved-symbols=ignore-all"]
    run([BIN / "sh-elf-gcc.exe", "-m2", "-mb", *L, d / "drv.o", d / "l.o", d / "stubs.o", "-lgcc", "-o", W / f"{name}.elf"], env=ENV)
    (W / f"{name}.sym").write_text(run([JO / "sh-elf/bin/nm.exe", "-n", W / f"{name}.elf"], env=ENV))
    tx = [l.split() for l in run([JO / "sh-elf/bin/objdump.exe", "-h", d / "l.o"], env=ENV).splitlines() if " .text" in l or " .rodata" in l]
    print(f"{name}: lifted builder object, " + ", ".join(f"{t[1]} {int(t[2], 16)} bytes" for t in tx) + f" ({OPT})")
def wsl(p):
    p = pathlib.Path(p).resolve().as_posix(); return "/mnt/" + p[0].lower() + p[2:]
src = "gfxcycles.c"
r = subprocess.run(["wsl.exe", "-d", "Ubuntu-24.04", "-e", "bash", "-c",
    f"gcc -O2 -fwrapv -fno-strict-aliasing -ffunction-sections -fdata-sections -w -DHAVE_STDINT_H -I'{wsl(YAB)}/yabause/src' '{wsl(HERE / src)}' -Wl,--gc-sections -lm -o '{wsl(W)}/{src[:-2]}' && '{wsl(W)}/{src[:-2]}' '{wsl(W)}/plain.elf' '{wsl(W)}/plain.sym' '{wsl(W)}/isl.elf' '{wsl(W)}/isl.sym' > '{wsl(W)}/cases.csv'"], capture_output=True, text=True)
print(r.stderr.strip())
import csv
rows = list(csv.DictReader(open(W / "cases.csv")))
for x in rows:
    pc, ic, py, iy = int(x["plain_cycles"]), int(x["isl_cycles"]), int(x["plain_ymodel"]), int(x["isl_ymodel"])
    print(f"{x['case']}: flat plain {pc:7d} islands {ic:6d} (ratio {ic / pc:.3f}); Yaba charges plain {py:7d} islands {iy:6d} (ratio {iy / py:.3f}); data accesses plain hi {x['plain_hi']} lo {x['plain_lo']} cart {x['plain_cart']}, islands hi {x['isl_hi']} lo {x['isl_lo']} cart {x['isl_cart']}")
