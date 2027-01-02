"""Check the assembled rk_place cursor paths with synthetic page counts."""
import argparse
from pathlib import Path
import struct

import cache_trial


def run(words, size, cursor):
    # Start before the cursor load and stop before the common shift or failure.
    # Only emulate the instructions in bands.s. All addresses here are relative.
    r = [0] * 16
    r[1], r[12] = size, 0x342
    pc, delayed, t = 0, None, False
    for _ in range(24):
        if pc in (24, 44):
            if delayed is not None:
                raise ValueError("Unexecuted delay slot")
            return r[4] if pc == 24 else None
        if pc < 0 or pc >= 2 * len(words) or pc % 2:
            raise ValueError("Unexpected cursor path")
        op = words[pc // 2]
        n, m = (op >> 8) & 15, (op >> 4) & 15
        lo, hi = op & 255, op >> 8
        signed = (lo ^ 128) - 128
        next_pc, delayed = (pc + 2 if delayed is None else delayed), None
        if op == 0x6082:
            r[0] = cursor
        elif op & 0xF00F == 0x6003:
            r[n] = r[m]
        elif op >> 12 == 0xE:
            r[n] = signed
        elif op >> 12 == 7:
            r[n] += signed
        elif op & 0xF00F == 0x3008:
            r[n] -= r[m]
        elif op & 0xF00F == 0x3006:
            t = r[n] > r[m]
        elif op & 0xF00F == 0x3002:
            t = r[n] >= r[m]
        elif hi == 0xCA:
            r[0] ^= lo
        elif hi in (0x8D, 0x8F):
            if t == (hi == 0x8D):
                delayed = pc + 4 + 2 * signed
        elif hi == 0x8B:
            if not t:
                next_pc = pc + 4 + 2 * signed
        elif op >> 12 == 0xA:
            delayed = pc + 4 + 2 * (((op & 4095) ^ 2048) - 2048)
        else:
            raise ValueError(f"Unexpected opcode {op:04x}")
        pc = next_pc
    raise ValueError("Cursor did not reach either exit")


def check(compiler):
    for variant in ("linear", "bands"):
        code = cache_trial.assemble(variant, compiler)
        words = struct.unpack(">920H", code)
        for count in range(705):
            arena = list(range(0x342, 0x2FF, -1))
            pool = list(reversed(range(count)))
            if count >= 64 and variant == "bands":
                pool[:64] = pool[32:64] + pool[:32]
            expected = arena + pool + [None, None]
            for cursor, page in enumerate(expected):
                actual = run(words, count, cursor)
                if actual != page:
                    raise ValueError((variant, count, cursor, page, actual))
        print(variant, "passed for pool sizes 0 through 704")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    check(parser.parse_args().compiler)
