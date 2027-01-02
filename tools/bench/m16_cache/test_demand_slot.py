"""Run with an M16 compiler root to check the assembled demand-slot adapter."""
import argparse
from pathlib import Path
import struct

from cache_trial import assemble

PICK = 0x060227B4
RESUME = 0x060145D4


def trace(code, group, answer):
    """Step the wrapper with a stub for the stock picker's unchanged inner loop."""
    words = struct.unpack(">30H", code)
    pc = 0
    stack = []
    local = {4: group, 8: 108, 9: 109, 10: 110, 11: 111, 12: 112}
    pr = 0x06016992
    tested = False
    for _ in range(28):
        op = words[pc]
        pc += 1
        if op == 0x6043:
            local[0] = local[4]
        elif op in (0x880e, 0x88ff):
            flag = local[0] == (14 if op == 0x880e else -1)
        elif op >> 8 == 0x8b:
            if not flag:
                pc += 1 + (op & 255)
        elif op == 0x4f22:
            stack.append(pr)
        elif op == 0x4f26:
            pr = stack.pop()
        elif op & 0xff0f == 0x2f06:
            stack.append(local[op >> 4 & 15])
        elif op == 0xe7ff:
            local[7] = -1
        elif op >> 8 == 0x95:
            local[5] = words[pc+1+(op & 255)]
        elif op >> 8 in (0xd0, 0xd3):
            at = ((pc + 1) & ~1) + 2 * (op & 255)
            local[op >> 8 & 15] = words[at] << 16 | words[at+1]
        elif op == 0x430b:
            assert words[pc] == 0xe601
            pc += 1
            assert local[3] == RESUME and local[4] == 14
            assert local[5] == 753 and local[7] == -1
            assert stack == [0x06016992, 108, 109, 110, 111, 112]
            tested = True
            pr = pc * 2 + 0x06026b84
            del stack[1:]
            local[0], local[4] = answer, None
        elif op == 0xe10c:
            local[1] = 12
        elif op == 0x3012:
            flag = local[0] >= local[1]
        elif op >> 8 == 0x8d:
            assert words[pc] == 0xe40e
            local[4] = 14
            pc += 1
            if flag:
                pc += op & 255
        elif op in (0x402b, 0x000b):
            assert not stack and words[pc] == 9 and pr == 0x06016992 and local[4] == group
            if op == 0x402b:
                assert local[0] == PICK
                return tested, None
            return tested, local[0]
        else:
            raise AssertionError(f"unexpected opcode {op:04x}")
    raise AssertionError("wrapper did not return")


def verify(code, *, control=False):
    for group in range(240):
        for answer in (*range(4, 12), 255):
            selected = not control and group == 14
            result = answer if selected and answer != 255 else None
            assert trace(code, group, answer) == (selected, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    verify(assemble("demand_slot", parser.parse_args().compiler))
    print("2160 demand picker paths passed")
