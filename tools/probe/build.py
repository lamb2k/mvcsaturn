#!/usr/bin/env python3
"""Build the Saturn timing probe: sources saturn/probe, output (ELF, map, 0.BIN, ISO, cue) under WORK (default: work/probe next to the worktrees).
Compiler and mkisofs come from the Jo Engine checkout AvP uses; the disc uses its IP.BIN. Nothing here is committed to git.
usage: build.py [WORK]   WORK default $MVC_WORK or <repo>/../../work/probe; JO = Jo Engine root (env, required)."""
import os, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORK = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MVC_WORK", str(REPO.parents[1] / "work/probe")))
JO = pathlib.Path(os.environ["JO"])
BIN = JO / "Compiler/WINDOWS/bin"
os.environ["PATH"] = str(BIN) + os.pathsep + os.environ["PATH"]
GCC, OBJCOPY = str(BIN / "sh-elf-gcc.exe"), str(BIN / "sh-elf-objcopy.exe")
NM = str(JO / "Compiler/WINDOWS/sh-elf/bin/nm.exe")
MKISOFS = str(JO / "Compiler/WINDOWS/Other Utilities/mkisofs.exe")
SRC = REPO / "saturn/probe"
GEN, OBJ, DISC = WORK / "gen", WORK / "obj", WORK / "disc"
for d in (GEN, OBJ, DISC):
    d.mkdir(parents=True, exist_ok=True)


def sh(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit(f"FAILED {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def main():
    sh([sys.executable, HERE / "gen_tiles.py", "--out", GEN])
    cf = ["-m2", "-mb", "-O2", "-fno-strict-aliasing", "-fno-builtin", "-fno-delete-null-pointer-checks", "-w", "-I", SRC] + os.environ.get("PROBE_CFLAGS", "").split()
    objs = []
    for f in ("main.c", "tiles.c", "vdp1.c"):
        o = OBJ / (f[:-2] + ".o"); sh([GCC] + cf + ["-c", SRC / f, "-o", o]); objs.append(o)
    for f in ("crt0.S", "kern.S"):
        o = OBJ / (f[:-2] + ".o"); sh([GCC, "-m2", "-mb", "-I", GEN, "-c", SRC / f, "-o", o]); objs.append(o)   # kern.S includes pdata.bin from GEN
    elf = WORK / "probe.elf"
    sh([GCC, "-m2", "-mb", "-nostartfiles", "-nostdlib", "-T", SRC / "probe.ld"] + objs + ["-lgcc", "-o", elf, f"-Wl,-Map={WORK / 'probe.map'}"], cwd=GEN)
    sh([OBJCOPY, "-O", "binary", "-j", ".text", elf, DISC / "0.BIN"])
    syms = {l.split()[2]: int(l.split()[0], 16) for l in sh([NM, elf]).splitlines() if len(l.split()) == 3}
    bend = syms["__bend"]
    size = (DISC / "0.BIN").stat().st_size
    print("0.BIN", size, "bytes; bss end", hex(bend), "results block", hex(syms["_res"]))
    if bend > 0x06080000:
        raise SystemExit("image overlaps the decode buffer at 0x06080000")
    for n in ("ABS.TXT", "CPY.TXT", "BIB.TXT"):
        (DISC / n).write_text("MVC SATURN PROBE (TEST TOOL, NO GAME DATA)\n")
    ip = JO / "Compiler/COMMON/IP.BIN"
    iso = WORK / "probe.iso"
    sh([MKISOFS, "-quiet", "-sysid", "SEGA SATURN", "-volid", "MVC_PROBE", "-generic-boot", ip, "-full-iso9660-filenames",
        "-abstract", "ABS.TXT", "-copyright", "CPY.TXT", "-biblio", "BIB.TXT", "-o", iso, "."], cwd=DISC)
    (WORK / "probe.cue").write_text(f'FILE "{iso.name}" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n')
    print("image", iso, iso.stat().st_size)


if __name__ == "__main__":
    main()
