"""Build the M17 telemetry objects and private guest experiments in a new directory."""
import argparse
import ast
from hashlib import sha256
from pathlib import Path
import subprocess

from cache_trial import TRIALS
from compare import require


def build_picker(here, tools, suffix, out):
    """Export both arms of the slot test. No caller is changed by this build."""
    address, entry, digest = TRIALS["demand_slot"]
    subprocess.run([tools/("as"+suffix), "-big", "-isa=sh2", "-o", "slot17.o",
                    here/"demand_slot.s"], cwd=out, check=True)
    subprocess.run([tools/("ld"+suffix), "-Ttext="+hex(address), "-e", entry,
                    "-o", "slot17.elf", "slot17.o"], cwd=out, check=True)
    subprocess.run([tools/("objcopy"+suffix), "-O", "binary", "-j", ".text",
                    "slot17.elf", "slot17.bin"], cwd=out, check=True)
    active = (out/"slot17.bin").read_bytes()
    require(len(active) == 60 and active[:4] == bytes.fromhex("6043880e")
            and sha256(active).hexdigest() == digest, "Unexpected synchronous picker")
    # cmp/eq #-1,r0 cannot match a group ID. Keep the address, size and branch intact.
    with (out/"stock17.bin").open("xb") as stream:
        stream.write(active[:3] + b"\xff" + active[4:])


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
    build_picker(here, tools, suffix, out)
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
