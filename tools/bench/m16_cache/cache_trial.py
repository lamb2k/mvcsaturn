"""Assemble the two M16 cache experiments. Work on copies of link sections only."""
import argparse
import os
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
# Build address, entry symbol and SHA-256 of the assembled .text including padding.
TRIALS = {
    "epoch": (0x0603E310, "entry", "3d36a59660a7198b2e118032179363fc13f1b43afd1176ade6ed374ae670096f"),
    "save": (0x0600F1C0, "redirect", "3236761540fb6ee52309c889b5a145c7d43e4d79541b96614b15fa1b6f14efdc"),
}
# Both trials use the original release layout, including the data counters.
SYMBOLS = {
    "_keep_ctr": 0x002D5018, "_rk_ctr": 0x002D4D34,
    "_keep_store": 0x0600F5A0, "_rk_room": 0x0603E2E8,
    "_stage_wake": 0x0600F1F4,
}


def assemble(name, compiler):
    address, entry, digest = TRIALS[name]
    tools = Path(compiler).resolve() / "sh-elf" / "bin"
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join((str(tools.parents[1] / "bin"), str(tools), env.get("PATH", "")))
    with TemporaryDirectory() as tmp:
        def run(tool, *args):
            subprocess.run([tools / (tool + ".exe"), *args], cwd=tmp, env=env, check=True)
        run("as", "-big", "--isa=sh2", "-o", "trial.o", HERE / (name + ".s"))
        run("ld", "-Ttext=" + hex(address), "-e", entry, "-o", "trial.elf", "trial.o")
        run("objcopy", "-j", ".text", "-O", "binary", "trial.elf", "text.bin")
        code = (Path(tmp) / "text.bin").read_bytes()
    if sha256(code).hexdigest() != digest:
        raise ValueError("Unexpected assembly output for " + name)
    return code


def experiment(sections, symbols, name, compiler):
    """Return a separate link_m12 section map. Reject different builds and stacked edits."""
    for symbol, expected in SYMBOLS.items():
        if symbols.get(symbol) != expected:
            raise ValueError("M16 symbol mismatch for " + symbol)
    base, block = sections[".blk_k"]
    origin, runtime = sections[".hw"]
    if base != 0x0600F1C0 or sha256(block).hexdigest() != (
        "8559e965d9826e0f89ffce06feee3a621fc0f7b10729d2556556065fccce790b"
    ):
        raise ValueError("Expected the unmodified M16 program cache")
    if origin != 0x06014000 or sha256(runtime).hexdigest() != (
        "2150d4c46bfd2e33770c9d38ce54a7a9c14914dc47234c6f5bee86af49315f42"
    ):
        raise ValueError("Expected the unmodified M16 runtime")
    code = assemble(name, compiler)
    result = sections.copy()
    if name == "epoch":
        # Drop the assembler alignment nop. The original literal pool stays in place.
        start = 0x0603E312 - origin
        result[".hw"] = origin, runtime[:start] + code[2:] + runtime[start + 28:]
    else:
        # Place the handler in the reserved padding. Never copy the .org fill bytes.
        buf = bytearray(block)
        buf[:24] = code[:24]
        buf[0x50E:0x512] = code[0x50E:0x512]
        result[".blk_k"] = base, bytes(buf)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path, help="Root of the M16 SH-2 compiler")
    args = parser.parse_args()
    for variant in TRIALS:
        print(variant, sha256(assemble(variant, args.compiler)).hexdigest())
