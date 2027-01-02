"""Execute the raw sector helpers on synthetic data with exact read/write bounds."""
import argparse
from pathlib import Path
import struct

import cache_trial

ENTRY, PUT = 0x06026B84, 0x0601091C
THIRD, DEST = 0x202EF4F8, 0x060E3010


def execute(code, tag, payload, *, expand=False, source=THIRD):
    """Model just the helper instructions. Stop at rk_put or the raw return."""
    def literal(pc, fmt):
        if pc < ENTRY:
            raise ValueError("Jump outside helper")
        return struct.unpack_from(fmt, code, pc - ENTRY)[0]

    output = bytearray()
    r = [0] * 16
    r[1], r[3], r[4], r[5], r[6] = source, DEST, tag, source, 0x12345678
    pc = ENTRY + (0x48 if expand else 0)
    delayed, t, macl = None, False, None
    for _ in range(5000):
        if pc == PUT and not expand:
            assert (r[5], r[6]) == (source, 0x12345678) and not output
            return r[4]
        if pc == 0 and expand:
            assert len(output) == 2048 and r[1] == source + len(payload)
            return bytes(output)
        op = literal(pc, ">H")
        hi, lo = op >> 8, op & 255
        n, m = hi & 15, lo >> 4
        signed = (lo ^ 128) - 128
        kind = op & 0xF00F
        nxt, delayed = pc + 2 if delayed is None else delayed, None
        if op == 9:
            pass
        elif op >> 12 == 0xD:
            r[n] = literal(((pc + 4) & ~3) + 4 * lo, ">I")
        elif op >> 12 == 9:
            r[n] = literal(pc + 4 + 2 * lo, ">h")
        elif op >> 12 == 0xE:
            r[n] = signed
        elif op >> 12 == 7:
            r[n] += signed
        elif kind == 0x6003:
            r[n] = r[m]
        elif kind == 0x6006:
            offset = r[m] - source
            assert offset >= 0 and offset % 4 == 0
            r[n] = struct.unpack_from(">I", payload, offset)[0]
            r[m] += 4
        elif kind == 0x2002:
            assert r[n] == DEST + len(output) and len(output) < 2048
            output.extend(struct.pack(">I", r[m]))
        elif kind == 0x3000:
            t = r[n] == r[m]
        elif kind == 0x200E:
            macl = (r[n] & 65535) * (r[m] & 65535)
        elif op == 0x021A:
            r[2] = macl
        elif kind == 0x600D:
            r[n] = r[m] & 65535
        elif kind == 0x3006:
            t = (r[n] & 0xffffffff) > (r[m] & 0xffffffff)
        elif kind == 0x2008:
            t = (r[n] & r[m]) == 0
        elif kind == 0x2009:
            r[n] &= r[m]
        elif op == 0x4019:
            r[0] = (r[0] & 0xffffffff) >> 8
        elif hi == 0xC8:
            t = (r[0] & lo) == 0
        elif hi == 0xC9:
            r[0] &= lo
        elif op & 0xF0FF == 0x4010:
            r[n] -= 1
            t = r[n] == 0
        elif hi in (0x89, 0x8B, 0x8D, 0x8F):
            if t == (hi in (0x89, 0x8D)):
                target = pc + 4 + 2 * signed
                if hi < 0x8D:
                    nxt = target
                else:
                    delayed = target
        elif op == 0x412B:
            delayed = r[1]
        elif op == 0x000B:
            delayed = 0
        else:
            raise ValueError(f"Unexpected opcode {op:04x} at {pc:08x}")
        pc = nxt
    raise ValueError("Raw sector helper did not terminate")


def checksum(payload):
    value = 0x524F4D44
    for word, in struct.iter_unpack(">I", payload):
        value = (((value << 1) | (value >> 31)) + word) & 0xffffffff
    return value


def load(code, key, payload, saved, owned=True):
    # Model the existing ownership and checksum gates before rk_whole.
    if not owned or checksum(payload) != saved:
        return None
    return execute(code, key, payload, expand=True)


def check(code, short):
    prefix = bytes(range(1, 65))
    raw = prefix + bytes(1984)
    # An empty buffer faults on any read. Neither wrong source nor wrong
    # sector should reach the padding loop.
    for sec in range(3840):
        tag = 0xF000 | (sec + 1)
        if sec % 3 != 2:
            assert execute(code, tag, b"") == tag
        else:
            assert execute(code, tag, b"", source=THIRD - 2048) == tag
            expected = (0x8000 if short else 0xF000) | (sec + 1)
            assert execute(code, tag, raw) == expected
    for offset in (64, 65, 255, 256, 1023, 2047):
        damaged = bytearray(raw)
        damaged[offset] = 1
        assert execute(code, 0xF003, damaged) == 0xF003
        assert execute(code, 0xF003, damaged, expand=True) == damaged
    for piece in (0, 1023, 1279):
        lead = bytes(range(256)) * 16
        triple = lead + (raw if piece == 0 else bytes(2048))
        sectors = []
        for j in range(3):
            data = triple[j * 2048:(j + 1) * 2048]
            tag = execute(code, 0xF000 | (3 * piece + j + 1), data,
                          source=THIRD - (2 - j) * 2048)
            size = 256 * (1 + ((tag >> 12) & 7))
            assert size == (256 if short and j == 2 else 2048)
            stored = data[:size]
            saved = checksum(stored)
            assert load(code, tag, stored, saved, owned=False) is None
            corrupt = bytearray(stored)
            corrupt[-1] ^= 1
            assert load(code, tag, corrupt, saved) is None
            sectors.append(load(code, tag, stored, saved))
        full = b"".join(sectors)
        assert triple == full
        for start, end in ((0, 4160), (4095, 4161), (4159, 4353), (4351, 6144)):
            assert triple[start:end] == full[start:end]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    for name in ("scan", "tail"):
        check(cache_trial.assemble(name, args.compiler), name == "tail")
        print(name, "passed 3840 sector keys, padding, bounds and readback checks")
