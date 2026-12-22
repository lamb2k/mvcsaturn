"""Check a master SH-2 VBlank RTE and its next instruction in irqreturn.tsv.

Only for the two-window 79a499ca observer. Verify image, tracer and capture
identity before use. Sequence is output order, serial counts all instructions
within the enabled windows. No claim about interrupt assertion time.
"""
from typing import NamedTuple


class Event(NamedTuple):
    seq: int
    field: int
    line: int
    kind: int
    serial: int
    pc: int
    a: int
    b: int
    c: int
    sp: int
    sr: int
    count: int
    task: int
    irq: int


ACCEPT, RETURN, INSTRUCTION = 1, 2, 3
ENTRY, RTE = 0x6014042, 0x6014086


def window(field):
    if 6503 <= field <= 6517:
        return 0
    if 7709 <= field <= 7719:
        return 1
    raise ValueError("outside trace window")


def parse(lines):
    rows = []
    for line in lines:
        values = tuple(map(int, line.split()))
        if len(values) != 14 or min(values) < 0 or max(values) > 0xffffffff:
            raise ValueError("invalid return record")
        r = Event(*values)
        window(r.field)
        if (r.seq != len(rows)+1 or r.seq > 12000 or r.line >= 263 or
                r.kind not in (ACCEPT, RETURN, INSTRUCTION) or r.count > 65535):
            raise ValueError("invalid event")
        if rows:
            p = rows[-1]
            if ((r.field, (r.line-232) % 263) < (p.field, (p.line-232) % 263)
                    or r.serial < p.serial + int(r.kind == INSTRUCTION)):
                raise ValueError("invalid event order")
        rows.append(r)
    if not rows:
        raise ValueError("empty return trace")
    return rows


def classify(rows, offset):
    """Classify only a complete RTE, target callback, NOP slot and successor."""
    if offset < 0 or offset+4 > len(rows):
        raise ValueError("incomplete return")
    rte, ret, slot, nxt = rows[offset:offset+4]
    n = rte.serial
    if (rte.kind != INSTRUCTION or rte.pc != RTE or rte.a != 0x2b or rte.b
            or rte.sp % 4 or ret.kind != RETURN or ret.serial != n
            or ret.a != rte.sp+8 or ret.sp != rte.sp or ret.sr != rte.sr
            or ret.pc & 1 or ret.b or ret.c):
        raise ValueError("invalid return frame")
    if (slot.kind != INSTRUCTION or slot.serial != n+1 or slot.pc != RTE+2
            or (slot.a, slot.b, slot.c) != (9, 1, 8) or slot.sp != ret.a
            or window(rte.field) != window(nxt.field)):
        raise ValueError("invalid delay slot or boundary")
    if nxt.pc != ret.pc or nxt.sp != ret.a or nxt.sr != slot.sr:
        raise ValueError("inconsistent return target")
    if nxt.kind == INSTRUCTION:
        if nxt.serial != n+2 or nxt.b or nxt.c != 7:
            raise ValueError("missing resumed instruction")
        return "resumed"
    if (nxt.kind != ACCEPT or nxt.serial != n+1 or (nxt.a, nxt.b, nxt.c) != (64, 15, 13)
            or (nxt.sr >> 4) & 15 >= nxt.b or offset+4 >= len(rows)):
        raise ValueError("unverified VBlank acceptance")
    entry = rows[offset+4]
    if (entry.kind != INSTRUCTION or entry.serial != n+2 or entry.pc != ENTRY
            or (entry.a, entry.b, entry.c) != (0x2fe6, 0, 3) or entry.sp != rte.sp
            or entry.sr != (nxt.sr | 0xf0) or window(entry.field) != window(rte.field)):
        raise ValueError("unverified handler entry")
    return "reentered"
