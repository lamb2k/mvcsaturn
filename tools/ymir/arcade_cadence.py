"""Validate MVC532 MAME input reads and tick writes against Saturn flip I/O.

Use the first countdown from 99 to 98 as a relative anchor. Equal input
reads alone do not establish equivalent combat, task phase or CPU decisions.
"""
from collections import defaultdict

from combat_trace import cadence

# Byte reads in order. The kick port is sampled twice on its low byte.
READS = ((2, 0xff00), (2, 0xff), (0, 0xff), (1, 0xff),
         (0, 0xff00), (1, 0xff), (2, 0xff00))


def check(lines, taps, saturn, *, skip_after_anchor=0):
    """Match a window starting N interrupts after the observed 99 to 98 edge.

    Only use a nonzero skip when an earlier per-interrupt sample proves
    the Saturn capture began late. Never search offsets for a better fit.
    """
    if type(skip_after_anchor) is not int or skip_after_anchor < 0:
        raise ValueError("invalid countdown offset")
    rows = [tuple(map(int, line.split())) for line in lines]
    if any(len(row) != 45 for row in rows) or len(saturn) < 2:
        raise ValueError("invalid combat window")
    start = next((i for i, row in enumerate(rows) if row[3] == 0x98), None)
    if not start or rows[start-1][3] != 0x99 or start+skip_after_anchor+len(saturn) > len(rows):
        raise ValueError("incomplete timer anchor")
    if rows[start-1][:2] != (rows[start][0]-1, rows[start][1]-1):
        raise ValueError("discontinuous timer anchor")
    for i in range(start, start+skip_after_anchor):
        if (not 0 <= rows[i][2] <= 127 or rows[i][0]+1 != rows[i+1][0] or rows[i][1]+1 != rows[i+1][1]
                or rows[i+1][3] != 0x98):
            raise ValueError("discontinuous skipped countdown")
    start += skip_after_anchor
    anchor = rows[start-1]
    if (anchor[0]+1 != rows[start][0] or anchor[1]+1 != rows[start][1]
            or not 0 <= anchor[2] <= 127):
        raise ValueError("discontinuous timer anchor")
    rows = rows[start:start+len(saturn)]
    first = rows[0][1]
    reads, writes = defaultdict(list), defaultdict(list)
    previous = -1
    for line in taps:
        f, gf, tick, kind, addr, value, mask = map(int, line.split())
        if f < previous or not 0 <= value <= 65535:
            raise ValueError("unordered or invalid tap")
        previous = f
        if not first <= gf < first+len(rows):
            continue
        if kind == 0:
            reads[gf].append((f, tick, addr, value, mask))
        elif kind == 1 and addr == 0xff4114 and mask == 0xff00:
            writes[gf].append((f, tick, (value >> 8) & 127))
        else:
            raise ValueError("unexpected tap")
    holds = []
    for i, (row, sample) in enumerate(zip(rows, saturn)):
        f, gf, tick = row[:3]
        if (gf != first+i or f != rows[0][0]+i or not 0 <= tick <= 127
                or sample["gf"] != saturn[0]["gf"]+i or len(sample["io"]) != 3):
            raise ValueError("discontinuous trace")
        if len(reads[gf]) != len(READS):
            raise ValueError(f"missing or repeated input read at {gf}")
        for event, (port, mask) in zip(reads[gf], READS):
            rf, rt, addr, value, actual_mask = event
            if (rf, rt, addr, actual_mask) != (f, tick, 0x804000+16*port, mask):
                raise ValueError(f"input phase or address at {gf}")
            if (value ^ sample["io"][port]) & mask:
                raise ValueError(f"input mismatch at {gf}")
        prior = rows[i-1][2] if i else anchor[2]
        if tick == prior:
            if writes[gf]:
                raise ValueError(f"write during repeated tick at {gf}")
            if i:  # The anchor transition lies outside the interval count.
                holds.append(gf)
        elif (tick != (prior+1) % 128 or len(writes[gf]) != 2
              or [(t, v) for _, t, v in writes[gf]] != [(prior, tick), (tick, tick)]
              or any(wf not in (f-1, f) for wf, _, _ in writes[gf])):
            raise ValueError(f"unverified tick advance at {gf}")
    return dict(first=first, reads=len(rows)*len(READS), holds=holds,
                cadence=cadence((row[1], row[2]) for row in rows))
