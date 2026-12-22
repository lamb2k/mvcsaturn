"""Measure fully observed level-15 intervals in the 2044923f SCU trace.

The master serial increments before each instruction callback. At a
forwarding callback it still denotes the previous instruction. A status
bit can stay set across multiple edges. Never count edges from that bit.
"""
from typing import NamedTuple

from irq_return import ACCEPT, INSTRUCTION, window


class Sample(NamedTuple):
    seq: int
    field: int
    line: int
    kind: int
    serial: int
    pc: int
    a: int
    b: int
    masked: int
    status: int
    level: int
    source: int
    sr: int
    pending: int
    count: int
    sp: int

    @property
    def scan(self):
        return 263*self.field + (self.line-232) % 263

    @property
    def priority(self):
        return (self.sr >> 4) & 15


def parse(lines):
    samples = []
    for line in lines:
        vals = tuple(map(int, line.split()))
        if len(vals) != 16 or min(vals) < 0 or max(vals) > 0xffffffff:
            raise ValueError("bad SCU record")
        r = Sample(*vals)
        window(r.field)
        if (r.seq != len(samples)+1 or r.seq > 50000 or r.line >= 263
                or r.kind > 7 or max(r.masked, r.status, r.pending) > 1
                or r.count > 65535 or r.level > 16):
            raise ValueError("bad trace order or width")
        if samples and (r.scan < samples[-1].scan or r.serial < samples[-1].serial):
            raise ValueError("backwards timestamp")
        samples.append(r)
    if not samples:
        raise ValueError("empty SCU trace")
    return samples


def measure(samples, count):
    """Require a single uninterrupted mask with one forward and a later latch.

    Reject partial windows and different service patterns. Cross-check
    acceptance against the companion irqreturn.tsv before using results.
    """
    matches = [i for i, r in enumerate(samples) if r.kind == 3 and r.count == count]
    if len(matches) != 1 or matches[0] < 6:
        raise ValueError("missing or ambiguous acceptance")
    i = matches[0]
    prev, start, sent, seen, latched, clear, accept = samples[i-6:i+1]
    if (window(prev.field) != window(accept.field)
            or [r.kind for r in samples[i-5:i+1]] != [0, 1, 0, 0, 0, 3]
            or prev.priority == 15 or prev.kind not in (0, 6, 7)
            or any(r.count != count or r.masked for r in samples[i-5:i+1])):
        raise ValueError("incomplete or interrupted mask span")
    if (not prev.serial < start.serial <= sent.serial < seen.serial < latched.serial
            < clear.serial == accept.serial or seen.serial != sent.serial+1
            or clear.scan != accept.scan or clear.pc+2 != accept.pc
            or clear.sp != accept.sp or clear.sr != accept.sr):
        raise ValueError("inconsistent instruction order")
    if ((sent.a, sent.b) != (0, 15) or (accept.a, accept.b) != (64, 15)
            or (start.status, sent.status, seen.status, latched.status,
                clear.status, accept.status) != (0, 1, 0, 1, 1, 1)):
        raise ValueError("unexpected VBlank status")
    for r in (start, sent, seen, latched, clear, accept):
        waiting = r.seq < clear.seq
        if ((r.priority == 15) != waiting or r.pending != int(not waiting)
                or (r.level, r.source) != ((0, 0) if r.seq < seen.seq else (15, 13))):
            raise ValueError("inconsistent mask or pending source")
    return dict(count=count, masked=clear.serial-start.serial,
                before_forward=sent.serial-start.serial+1,
                until_latch=latched.serial-seen.serial,
                after_latch=clear.serial-latched.serial,
                lines=clear.scan-start.scan, accept_field=accept.field,
                accept_line=accept.line)


def decode_interval(samples, instructions, count):
    """Partition two adjacent decode probes around one verified acceptance."""
    result = measure(samples, count)
    end = next(i for i, r in enumerate(samples) if r.kind == 3 and r.count == count)
    start, accept = samples[end-5], samples[end]
    decodes = [r for r in instructions if r.kind == INSTRUCTION and
               r.pc == 0x60420ec and r.count in (count-1, count)]
    if len(decodes) != 2 or [r.count for r in decodes] != [count-1, count]:
        raise ValueError("missing adjacent decodes")
    left, right = decodes
    if (window(left.field) != window(right.field) or window(left.field) != window(start.field)
            or not left.serial < start.serial < accept.serial < right.serial
            or any(r.a != 0x2f86 or r.b for r in decodes)):
        raise ValueError("mask not enclosed by decode probes")
    events = [r for r in instructions if r.kind == ACCEPT and left.seq < r.seq < right.seq]
    if len(events) != 1:
        raise ValueError("expected a single interrupt")
    event = events[0]
    if (event.field, event.line, event.serial, event.pc, event.a, event.b,
        event.c, event.sp, event.sr, event.count) != (
            accept.field, accept.line, accept.serial, accept.pc, accept.a, accept.b,
            accept.source, accept.sp, accept.sr, count):
        raise ValueError("mismatched interrupt streams")
    return dict(result, before_mask=start.serial-left.serial,
                after_mask=right.serial-accept.serial, total=right.serial-left.serial)
