"""Exercise the assembled first-read decision with synthetic RAM and slot answers."""
import argparse
from itertools import product
from pathlib import Path
import struct

from cache_trial import assemble

ENTRY = 0x06026B84
TABLE = 0x002D4D98
ROOM = 0x0600F434
SLOT = 0x0028C2AC
STOP = 0x0028E5CE
RESUME = 0x0028E578
HELPER = 0x0245DDC0
LOOKUP = 0x0028E60C
ACTIVE = 0x0600F16C
ENABLED = 0x0028E664
SAVED = 0x002D4D78


def execute(code, again, mode, dest, size, busy, free, *, enabled=1, saved=0, result_id=0):
    def read(at, fmt):
        if not ENTRY <= at < ENTRY + len(code):
            raise ValueError(f"Unexpected instruction or literal address {at:#x}")
        return struct.unpack_from(fmt, code, at - ENTRY)[0]

    r = [0] * 16
    r[0], r[8], r[9], r[10] = again, dest, 37, size
    keep = r[8:].copy()
    pc, delay, ret, flag = ENTRY, None, None, False
    calls = []
    memory = {ENABLED: enabled, SAVED: saved}
    for _ in range(300):
        if pc in (STOP, RESUME):
            if r[8:] != keep or delay is not None or (pc == RESUME and r[0] != 7):
                raise ValueError("Corrupted continuation")
            return pc, calls
        if pc == HELPER:
            calls.append((pc, *r[4:8]))
            if memory[SAVED]:
                raise ValueError("Overwrote a saved group")
            memory[SAVED] = result_id
            r[:8] = [0] + [0xABCDABCD] * 7
            pc = ret
            continue
        if pc in (ROOM, SLOT):
            calls.append((pc, r[4]))
            result = (0 if free else -1) if pc == ROOM else 7
            r[:8] = [result] + [0xABCDABCD] * 7
            pc = ret
            continue
        op = read(pc, ">H")
        target, delay = (delay if delay is not None else pc + 2), None
        n, lo = (op >> 8) & 15, op & 255
        offset = (lo ^ 128) - 128
        if op == 0x0009:
            pass
        elif op == 0x2008:
            flag = r[0] == 0
        elif op == 0x6010:
            if r[1] != 0x260C3285:
                raise ValueError("Wrong fight mode address")
            r[0] = mode
        elif op == 0x6012:
            r[0] = memory[r[1]]
        elif op == 0x2102:
            calls.append(("write", r[1], r[0]))
        elif op == 0x3090:
            flag = r[0] == r[9]
        elif op in (0x6493, 0x6583, 0x66A3):
            r[n] = r[(op >> 4) & 15]
        elif op == 0x6011:
            index, extra = divmod(r[1] - TABLE, 20)
            if extra or not 0 <= index < 32:
                raise ValueError("Bad entry read")
            r[0] = int(index == busy)
        elif op >> 12 == 13:
            r[n] = read(((pc + 4) & ~3) + lo * 4, ">I")
        elif op >> 12 == 9:
            r[n] = read(pc + 4 + lo * 2, ">h")
        elif op >> 12 == 14:
            r[n] = offset
        elif op >> 12 == 7:
            r[n] += offset
        elif op == 0x8808:
            flag = r[0] == 8
        elif op == 0x3812:
            flag = r[8] >= r[1]
        elif op == 0x3A16:
            flag = r[10] > r[1]
        elif op == 0x4210:
            r[2] -= 1
            flag = r[2] == 0
        elif op == 0x34AC:
            r[4] += r[10]
        elif op in (0x4419, 0x4409):
            r[4] >>= 8 if op == 0x4419 else 2
        elif op == 0x4011:
            flag = r[0] >= 0
        elif op == 0x6483:
            r[4] = r[8]
        elif op >> 8 in (0x89, 0x8B):
            if flag == (op >> 8 == 0x89):
                target = pc + 4 + 2 * offset
        elif op >> 8 == 0x8F:
            if not flag:
                delay = pc + 4 + 2 * offset
        elif op in (0x410B, 0x412B):
            delay = r[1]
            if op == 0x410B:
                ret = pc + 4
        else:
            raise ValueError(f"Unexpected opcode {op:#x}")
        pc = target
    raise ValueError("Scan did not finish")


def check(compiler):
    for name in ("scanfirst", "savefirst"):
        code = assemble(name, compiler)
        count = 0
        for case in product((0, 1, 0x80000000), (0, 8, 9),
                            (0x1FFFFC, 0x200000, 0x243CF0, 0x300000, 0x02400000),
                            (16, 20340, 20480, 20481, 43792), (0, 1), (0, 38, 239), (0, 38, 39)):
            again, mode, dest, size, enabled, saved, result_id = case
            calls = []
            if again:
                calls.append((SLOT, dest))
            elif (name == "savefirst" and enabled and not saved and mode == 8
                  and 0x200000 <= dest < 0x300000 and size <= 20480):
                calls.append((HELPER, 37, dest, size, 1))
                if result_id == 38:
                    calls.append(("write", LOOKUP, ACTIVE))
            actual = execute(code, again, mode, dest, size, -1, False,
                             enabled=enabled, saved=saved, result_id=result_id)
            if actual != (RESUME if again else STOP, calls):
                raise ValueError((name, case, actual))
            count += 1
        print(name, "passed", count, "cases")

    for name in ("probe", "admit"):
        code = assemble(name, compiler)
        count = 0
        for case in product((0, 1, 0x80000000), (0, 8, 9),
                            (0x1FFFFC, 0x200000, 0x243CF0, 0x300000, 0x02400000),
                            (16, 4096, 4097, 20340, 20480, 20481, 43792),
                            (-1, 0, 15, 31), (False, True)):
            again, mode, dest, size, busy, free = case
            eligible = (not again and mode == 8 and 0x200000 <= dest < 0x300000
                        and size <= 20480 and busy == -1)
            calls = [(ROOM, (size + 4095) // 4096)] if eligible else []
            proceed = again or (eligible and free and name == "admit")
            if proceed:
                calls.append((SLOT, dest))
            actual = execute(code, *case)
            if actual != (RESUME if proceed else STOP, calls):
                raise ValueError((name, case, actual))
            count += 1
        print(name, "passed", count, "cases")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    check(parser.parse_args().compiler)
