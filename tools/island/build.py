#!/usr/bin/env python
"""Cycle model of the object list builder with and without the native islands (runtime lane 3; MODELLED, SH-2 interpreter, flat RAM).
Lifts 0x24748 twice (islands off / on), compiles both for the SH-2 as the image does (lift_sh2.py's memory patch, -m2 -mb -ffixed-r14), links each with drv.c and stubs,
builds the host harness islcycles.c against the Yabause interpreter source (pinned, fetched under the work folder, not vendored) and runs it on captured loop inputs.
usage: build.py CAPTURE.BIN [...]    env: MVC_CODE_OUT MVC_WORK SH2_TOOLS YABAUSE (yabause checkout, default MVC_WORK/../interp/yabause)  [OPT=-Os]
Output: MVC_WORK/island/{plain,isl}.elf, cases.csv, summary on stdout."""
import os, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"]); W = pathlib.Path(os.environ["MVC_WORK"]) / "island"
JO = pathlib.Path(os.environ["SH2_TOOLS"]); BIN = JO / "bin"
YAB = pathlib.Path(os.environ.get("YABAUSE", pathlib.Path(os.environ["MVC_WORK"]).parent / "interp" / "yabause"))
OPT = os.environ.get("OPT", "-Os")
FILL = os.environ.get("FILL") == "1"        # FILL=1: the graphics RAM fill loop f_1326 instead of the object list builder (harness fillcycles.c, no capture files)
SPRITE = os.environ.get("SPRITE") == "1"    # SPRITE=1: the sprite list builder f_24c2a (island at its entry loop 0x24e54), harness spritecycles.c
FN = "24c2a" if SPRITE else "1326" if FILL else "24748"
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
    (d / "list.txt").write_text(FN)
    run([sys.executable, "-I", REPO / "tools/code/lift68k.py", d, "mem", f"@{d / 'list.txt'}"], env=dict(ENV, LIFT_ISLANDS=isl))
    lift_sh2.patch(d / "lifted_mem.c")
    txt = (d / "lifted_mem.c").read_text()
    calls = sorted(set(re.findall(r"extern void f_([0-9a-f]+)\(void\);", txt)))
    (d / "stubs.c").write_text("".join(f"void f_{c}(void){{}}\n" for c in calls))
    F = ["-m2", "-mb", OPT, "-ffixed-r14", "-fno-strict-aliasing", "-w", "-I", REPO / "saturn/rt", "-I", REPO / "saturn/game"] + (["-DFILL"] if FILL else []) + (["-DSPRITE"] if SPRITE else [])
    run([BIN / "sh-elf-gcc.exe", *F, "-c", d / "lifted_mem.c", "-o", d / "l.o"], env=ENV)
    run([BIN / "sh-elf-gcc.exe", *F, "-c", HERE / "drv.c", "-o", d / "drv.o"], env=ENV)
    run([BIN / "sh-elf-gcc.exe", *F, "-c", d / "stubs.c", "-o", d / "stubs.o"], env=ENV)
    L = ["-nostdlib", "-nostartfiles", "-Wl,--section-start=.text=0x06010000", "-Wl,--section-start=.data=0x06200000", "-Wl,--section-start=.bss=0x06300000", "-Wl,-e,_drv_run",
         "-Wl,--unresolved-symbols=ignore-all"]
    run([BIN / "sh-elf-gcc.exe", "-m2", "-mb", *L, d / "drv.o", d / "l.o", d / "stubs.o", "-lgcc", "-o", W / f"{name}.elf"], env=ENV)
    (W / f"{name}.sym").write_text(run([JO / "sh-elf/bin/nm.exe", "-n", W / f"{name}.elf"], env=ENV))
    tx = [l.split() for l in run([JO / "sh-elf/bin/objdump.exe", "-h", d / "l.o"], env=ENV).splitlines() if " .text" in l or " .rodata" in l]
    print(f"{name}: lifted builder object, " + ", ".join(f"{t[1]} {int(t[2], 16)} bytes" for t in tx) + f" ({OPT})")
def wsl(p):
    p = pathlib.Path(p).resolve().as_posix(); return "/mnt/" + p[0].lower() + p[2:]
src = "spritecycles.c" if SPRITE else "fillcycles.c" if FILL else "islcycles.c"
args = "" if FILL or SPRITE else " " + " ".join(f"'{wsl(c)}'" for c in sys.argv[1:])
r = subprocess.run(["wsl.exe", "-d", "Ubuntu-24.04", "-e", "bash", "-c",
    f"gcc -O2 -fwrapv -fno-strict-aliasing -ffunction-sections -fdata-sections -w -DHAVE_STDINT_H -I'{wsl(YAB)}/yabause/src' '{wsl(HERE / src)}' -Wl,--gc-sections -lm -o '{wsl(W)}/{src[:-2]}' && '{wsl(W)}/{src[:-2]}' '{wsl(W)}/plain.elf' '{wsl(W)}/plain.sym' '{wsl(W)}/isl.elf' '{wsl(W)}/isl.sym'{args} > '{wsl(W)}/cases.csv'"], capture_output=True, text=True)
print(r.stderr.strip())
import csv
rows = list(csv.DictReader(open(W / "cases.csv")))
if SPRITE:
    for x in rows:
        print(f"sprite call, {int(x['entries']):4d} entries: plain {int(x['plain_cycles']):6d} cycles, island {int(x['isl_cycles']):6d} cycles, ratio {int(x['isl_cycles']) / int(x['plain_cycles']):.3f}")
elif FILL:
    for x in rows:
        print(f"fill {int(x['bytes']):6d} bytes: plain {int(x['plain_cycles']):8d} cycles, island {int(x['isl_cycles']):6d} cycles, ratio {int(x['isl_cycles']) / int(x['plain_cycles']):.3f}   ({int(x['plain_cycles']) / int(x['bytes']) * 4:.1f} cycles per word pair plain)")
elif rows:
    n = len(rows); P = sum(int(x["plain_cycles"]) for x in rows); I = sum(int(x["isl_cycles"]) for x in rows)
    pi = sum(int(x["plain_insns"]) for x in rows); ii = sum(int(x["isl_insns"]) for x in rows); e = sum(int(x["entries"]) for x in rows)
    print(f"cases (frames) {n}, entries {e} ({e / n:.0f} a frame)" + chr(10) + f"plain cycles {P / n:.0f} a frame, islands {I / n:.0f} a frame, ratio {I / P:.3f}" + chr(10) + f"plain insns {pi / n:.0f}, islands {ii / n:.0f}, ratio {ii / pi:.3f}")
    ps = sorted(int(x["plain_cycles"]) for x in rows); isx = sorted(int(x["isl_cycles"]) for x in rows)
    print(f"p99 frame: plain {ps[int(n * .99)]}, islands {isx[int(n * .99)]}; max plain {ps[-1]} islands {isx[-1]}   (one 60 Hz frame = 480,234 cycles)")
