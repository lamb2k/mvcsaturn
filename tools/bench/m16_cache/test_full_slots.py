"""Exhaustively check the M16 asynchronous slot filter against fixed-slot admission."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

BASE = 0x06026B84
RES = 0x06019B04
PICK = 0x060227B4


def build(compiler):
    tools = compiler.resolve() / "sh-elf" / "bin"
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join((str(tools.parents[1] / "bin"), str(tools), env.get("PATH", "")))
    source = Path(__file__).resolve().with_name("full_slots.s")
    with TemporaryDirectory() as tmp:
        def run(tool, *args):
            subprocess.run([tools / (tool + ".exe"), *args], env=env, cwd=tmp, check=True)
        run("as", "-big", "--isa=sh2", "-o", "guard.o", source)
        run("ld", "-Ttext=" + hex(BASE), "-e", "entry", "-o", "guard.elf", "guard.o")
        run("objcopy", "-j", ".text", "-O", "binary", "guard.elf", "guard.bin")
        return (Path(tmp) / "guard.bin").read_bytes()


def execute(code, group, empty):
    """Return (target, result, words read). Only model the filter's SH-2 subset."""
    r0 = r1 = r2 = None
    pc = 0
    reads = 0
    flag = False
    for _ in range(80):
        if not 0 <= pc <= len(code) - 2:
            raise ValueError("Invalid instruction address")
        op, = struct.unpack_from(">H", code, pc)
        pc += 2
        if op == 0x6043:
            r0 = group
        elif op >> 8 == 0x88:
            flag = r0 == ((op & 255) ^ 128) - 128
        elif op >> 8 in (0x89, 0x8b):
            if flag == (op >> 8 == 0x89):
                pc += 2 + 2 * (((op & 255) ^ 128) - 128)
        elif op >> 8 in (0xd0, 0xd1):
            off = ((pc + 2) & ~3) + (op & 255) * 4
            value, = struct.unpack_from(">I", code, off)
            if op >> 8 == 0xd1:
                r1 = value
            else:
                r0 = value
        elif op == 0xe20c:
            r2 = 12
        elif op == 0x6015:
            if r1 != RES + 2 * reads or reads >= 12:
                raise ValueError("Invalid slot read")
            r0 = -1 if empty & (1 << reads) else reads
            r1 += 2
            reads += 1
        elif op == 0x4210:
            r2 -= 1
            flag = r2 == 0
        elif op == 0xe0ff:
            r0 = -1
        elif op == 0x000b and code[pc:pc+2] == b"\x60\x0c":
            return None, r0 & 255, reads
        elif op == 0x402b and code[pc:pc+2] == b"\x00\x09":
            return r0, None, reads
        else:
            raise ValueError(f"Unexpected SH-2 word {op:04x}")
    raise ValueError("Unbounded slot search")


def check(code):
    if not 0 < len(code) <= 148:
        raise ValueError("Invalid runtime footprint")
    count = 0
    for mask in range(4096):
        for group in (0, 10, 14, 239):
            expected = ((PICK, None, 0) if group == 10 else
                        (PICK, None, (mask & -mask).bit_length()) if mask else
                        (None, 255, 12))
            if execute(code, group, mask) != expected:
                raise ValueError((group, mask, expected))
            count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    block = build(parser.parse_args().compiler)
    print(len(block), "bytes", check(block), "cases")
