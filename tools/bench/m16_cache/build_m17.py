"""Compile the M17 selector and telemetry objects into a new private directory."""
import argparse
import ast
from pathlib import Path
import subprocess

from compare import require


def flags(path):
    """Use only the maker's literal switch lists. Importing the linker starts a build."""
    names = ("BASE", "D_ALL", "D_TELE")
    result = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        name = getattr(node.targets[0], "id", None)
        if name in names:
            call = node.value
            require(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "split" and not call.args and not call.keywords
                    and name not in result, "Changed compiler flags")
            result[name] = ast.literal_eval(call.func.value).split()
    require(set(names) == set(result), "Missing maker flags")
    return result


def build(compiler, out):
    here = Path(__file__).resolve().parent
    maker = here.parents[2]/"maker/link12"
    src = maker/"src"
    cw = src/"cw_saturn"
    repo = src/"repo_saturn"
    options = flags(maker/"link_m12.py")
    inc = [opt for folder in (cw, cw/"rt", src/"cw_kit/saturn", src/"sh2zam/saturn/include",
                              repo/"gfx", repo) for opt in ("-I", folder)]
    out.mkdir()
    for n in (16, 17):
        args = ["-DMVC_M17"] if n == 17 else []
        subprocess.run([compiler, *options["BASE"], *inc, *options["D_ALL"], "-Os",
                        *options["D_TELE"], *args, "-c", src/"speed/tele/tele.c",
                        "-o", "tele%d.o" % n], check=True, cwd=out)
    before, after = [(out/("tele%d.o" % n)).read_bytes() for n in (16, 17)]
    label = b"M16 S#  # HZ"
    require(before.count(label) == 1 and after == before.replace(label, b"M17 S#  # HZ"),
            "Unexpected telemetry change")
    for name in ("m17_bank", "stage_read", "m17_restore", "m17_program"):
        args = ["-DTRIAL4_EXPECTED=0xeacc6a99u"] if name == "stage_read" else []
        if name == "m17_program":
            args = ["-DTRIAL4_PROGRAM"]
        subprocess.run([compiler, "-mb", "-m2", "-Os", "-ffreestanding", "-fno-builtin",
                        "-fomit-frame-pointer", "-DMVC_M17", *args, "-c", here/(name+".c"),
                        "-o", name+".o"], cwd=out, check=True)
    tools = compiler.parents[1]/"sh-elf/bin"
    suffix = compiler.suffix
    subprocess.run([tools/("ld"+suffix), "-Ttext=0x027f9000", "-e", "_stage_read",
                    "-o", "stage17.elf", "stage_read.o", "m17_bank.o"], cwd=out, check=True)
    subprocess.run([tools/("objcopy"+suffix), "-O", "binary", "-j", ".text",
                    "stage17.elf", "stage17.bin"], cwd=out, check=True)
    require(0 < (out/"stage17.bin").stat().st_size <= 1020, "Stage adapter exceeds reservation")
    subprocess.run([tools/("nm"+suffix), "-n", "stage17.elf"], cwd=out, check=True)
    subprocess.run([tools/("ld"+suffix), "-Ttext=0x202384e4", "-e", "_m17_program",
                    "-o", "program17.elf", "m17_program.o", "m17_restore.o"], cwd=out, check=True)
    subprocess.run([tools/("objcopy"+suffix), "-O", "binary", "-j", ".text",
                    "program17.elf", "program17.bin"], cwd=out, check=True)
    require(0 < (out/"program17.bin").stat().st_size <= 1276, "Program adapter exceeds packet")
    subprocess.run([tools/("nm"+suffix), "-n", "program17.elf"], cwd=out, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.compiler.resolve(), args.out.resolve())
