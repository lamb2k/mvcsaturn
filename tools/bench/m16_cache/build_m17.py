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
    subprocess.run([compiler, "-mb", "-m2", "-Os", "-ffreestanding", "-fno-builtin",
                    "-fomit-frame-pointer", "-DMVC_M17", "-c", here/"m17_bank.c",
                    "-o", "m17_bank.o"], cwd=out, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.compiler.resolve(), args.out.resolve())
