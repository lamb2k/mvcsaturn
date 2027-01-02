"""Execute the two assembled M16 eviction paths against synthetic cache layouts.

Only the original rk_mine and rk_in calls are simulated at their boundaries.
No disc data, memory dumps or console access are required.
"""
import argparse
from pathlib import Path
from random import Random
import struct

import cache_trial

ENTRY, HELPER, RESUME = 0x06010A00, 0x06026B84, 0x06010A3E
MINE, CHECK = 0x0601067C, 0x060107A0
BASE, LIMIT = 0x002D4834, 0x002D4D34
BAD = 65535


def fit(tags, page, size, floor):
    """Unit bitmap used by the guest's page test."""
    mask = 0
    for key, start in tags:
        if key and (start & ~15) == page:
            mask |= ((1 << (1 + ((key >> 12) & 7))) - 1) << (start - page)
    for j in range(floor, 17 - size):
        if not (mask & (((1 << size) - 1) << j)):
            return page + j
    return BAD


def execute(code, tags, size, floors, reserved):
    def read(pc, fmt):
        offset = pc - ENTRY if pc < HELPER else pc - HELPER + 220
        return struct.unpack_from(fmt, code, offset)[0]

    def index(p):
        if not BASE <= p < LIMIT or (p - BASE) % 8:
            raise ValueError("Invalid directory pointer")
        return (p - BASE) // 8

    mem = [list(row) for row in tags]
    r = [0] * 16
    r[0], r[8], r[10], r[13] = BAD, size, BASE, LIMIT - 8
    counter = 17
    pc, delayed, t, ret = ENTRY, None, False, None
    for _ in range(20000):
        if pc == RESUME:
            if delayed is not None or r[8] != size or r[10] != BASE:
                raise ValueError("Bad return")
            return r[12], list(map(tuple, mem)), counter - 17
        if pc in (MINE, CHECK):
            p = r[4] & ~15
            if pc == MINE:
                ans = int(r[4] - p >= floors.get(p, 16))
            else:
                if p != r[4] or r[5] != size:
                    raise ValueError("Bad search arguments")
                ans = BAD if p in reserved else fit(mem, p, size, floors.get(p, 16))
            r[:8] = [ans] + [0xCDCDCDCD] * 7
            pc = ret
            continue
        op = read(pc, ">H")
        n, m = (op >> 8) & 15, (op >> 4) & 15
        hi, lo = op >> 8, op & 255
        signed = (lo ^ 128) - 128
        kind = op & 0xF00F
        nxt, delayed = pc + 2 if delayed is None else delayed, None
        if op == 9:
            pass
        elif kind == 0x6003:
            r[n] = r[m]
        elif kind == 0x6001:
            val = mem[index(r[m])][0]
            r[n] = (val ^ 32768) - 32768
        elif kind == 0x600D:
            r[n] = r[m] & 65535
        elif op == 0x85D1:
            r[0] = (mem[index(r[13])][1] ^ 32768) - 32768
        elif op == 0x81D1:
            mem[index(r[13])][1] = r[0] & 65535
        elif kind == 0x2001:
            mem[index(r[n])][0] = r[m] & 65535
        elif op == 0x5576 and r[7] == LIMIT:
            r[5] = counter
        elif op == 0x1756 and r[7] == LIMIT:
            counter = r[5]
        elif op >> 12 == 0xD:
            r[n] = read(((pc + 4) & ~3) + 4 * lo, ">I")
        elif op >> 12 == 9:
            r[n] = read(pc + 4 + 2 * lo, ">h")
        elif op >> 12 == 0xE:
            r[n] = signed
        elif op >> 12 == 7:
            r[n] += signed
        elif op == 0x4118:
            r[1] <<= 8
        elif op in (0x4019, 0x4009):
            r[0] = (r[0] & 0xffffffff) >> (8 if op == 0x4019 else 2)
        elif kind == 0x2008:
            t = (r[n] & r[m]) == 0
        elif kind == 0x2009:
            r[n] &= r[m]
        elif kind == 0x200A:
            r[n] ^= r[m]
        elif hi == 0xC9:
            r[0] &= lo
        elif kind == 0x300C:
            r[n] += r[m]
        elif kind == 0x3000:
            t = r[n] == r[m]
        elif kind == 0x3002:
            t = (r[n] & 0xffffffff) >= (r[m] & 0xffffffff)
        elif op == 0x4011:
            t = r[0] >= 0
        elif hi in (0x89, 0x8B):
            if t == (hi == 0x89):
                nxt = pc + 4 + 2 * signed
        elif op >> 12 == 0xA:
            delayed = pc + 4 + 2 * (((op & 4095) ^ 2048) - 2048)
        elif op in (0x410B, 0x412B):
            delayed = r[1]
            if op == 0x410B:
                ret = pc + 4
        else:
            raise ValueError(f"Unknown opcode {op:04x} at {pc:08x}")
        pc = nxt
    raise ValueError("Eviction did not terminate")

def reference(tags, size, floors, reserved, keep):
    """Search by temporarily dropping the oldest entries. Use interval comparisons."""
    dest = BAD
    removed, stale = set(), set()
    for j in reversed(range(len(tags))):
        key, at = tags[j]
        if not key:
            continue
        page = at & ~15
        if at - page < floors.get(page, 16):
            stale.add(j)
            continue
        removed.add(j)
        if page in reserved:
            continue
        for candidate in range(page + floors[page], page + 17 - size):
            if all(not k or a >= candidate + size or a + ((k >> 12) & 7) < candidate
                   for k, a in tags[:j]):
                dest = candidate
                break
        if dest != BAD:
            break
    if keep:
        removed = {j for j in removed if tags[j][1] < dest + size
                   and tags[j][1] + ((tags[j][0] >> 12) & 7) >= dest}
    return dest, [(0 if j in removed or j in stale else k, at)
                  for j, (k, at) in enumerate(tags)], len(removed)


def cases():
    for seed in range(256):
        rng = Random(seed)
        pages = [0, 16, 0x2b00, 0x3000, 0x3420]
        floors = {p: (rng.randrange(17) if p >= 0x3000 else 0) for p in pages}
        reserved = {p for p in pages if p < 0x3000 and rng.randrange(3) == 0}
        if seed % 8 == 0:
            reserved = set(pages[:3])
            floors.update({p: 16 for p in pages[3:]})
        tags = []
        for p in pages:
            i = 0
            while i < 16:
                size = rng.randint(1, min(16 - i, 8))
                high = 15 if size == 8 and rng.randrange(2) else size - 1
                tags.append(((high << 12) | (len(tags) + 1), p + i))
                i += size
        tags.extend([(0, 0)] * (160 - len(tags)))
        rng.shuffle(tags)
        for size in range(1, 9):
            yield tags, size, floors, reserved
    # Force a search through the entire directory with no permitted destination.
    yield [(0, 0)] * 160, 8, {}, set()
    yield [(i + 1, i) for i in range(160)], 8, {p: 0 for p in range(0, 160, 16)}, set(range(0, 160, 16))


def full_directory(code, keep):
    """Replay the full-directory layouts from the M16 memory report."""
    rng = Random(16)
    orders = [list(range(160)), [j % 40 * 4 + j // 40 for j in range(160)]]
    orders.extend(rng.sample(range(160), 160) for _ in range(1000))
    losses = []
    for order in orders:
        # Four 1 KiB entries per page, oldest at index 159. The common
        # insertion code has already reclaimed one tag before this hook.
        tags = [(0x3000 | (i + 1), slot * 4) for i, slot in enumerate(order)][::-1]
        tags[-1] = (0, tags[-1][1])
        dest, after, count = execute(code, tags, 8, {16 * i: 0 for i in range(40)}, set())
        age = {slot: i for i, slot in enumerate(order, 1)}
        cutoff = min(max(age[i], age[i + 1]) for i in range(159) if i % 4 != 3)
        # The first adjacent pair to become available must include the cutoff
        # slot. The page search chooses the lower pair in case of a tie.
        candidates = [i for i in range(159) if i % 4 != 3
                      and max(age[i], age[i + 1]) == cutoff]
        first = min(candidates)
        expected = {order[0], first, first + 1} if keep else set(order[:cutoff])
        gone = {at // 4 for key, at in after if not key}
        if dest != first * 4 or gone != expected or count + 1 != len(expected):
            raise ValueError((dest, first, gone, expected, count))
        losses.append(len(gone))
    sample = sorted(losses[2:])
    return losses[0], losses[1], sample[499], sample[949]


def check(compiler):
    for variant in ("discard", "span"):
        code = cache_trial.assemble(variant, compiler)
        for i, case in enumerate(cases(), 1):
            actual = execute(code, *case)
            expected = reference(*case, keep=variant == "span")
            if actual != expected:
                raise ValueError((variant, i, actual, expected))
        print(variant, "passed", i, "cases")
        actual = full_directory(code, keep=variant == "span")
        expected = (2, 2, 3, 3) if variant == "span" else (2, 41, 13, 24)
        if actual != expected:
            raise ValueError((variant, actual, expected))
        print(variant, "grouped, striped, shuffled p50/p95", *actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    check(parser.parse_args().compiler)
