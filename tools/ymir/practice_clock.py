"""Compare the MVC2053 arcade fixture's fight updates and timer writes.

Retain the position relative to controller reads even when the same
update performs the same write. A timer write can straddle a new IRQ.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Timeline:
    parity: int
    update_polls: tuple
    timer_writes: tuple
    timer_polls: tuple


def timeline(rows, start, count, phase, irq):
    """Read clock.tsv in execution order, within a half-open capture window.

    phase and irq are the two actual counter words just before the first
    input read. Include the optional warm-entry phase store in the trace.
    """
    if start < 1 or count < 1 or not (0 <= phase <= 65535 and 0 <= irq <= 65535):
        raise ValueError("invalid window")
    updates, timers, polls = [], [], []
    seen = 0
    previous = start
    pending = False
    for index, (frame, pc, address, value, mask) in enumerate(rows):
        if not previous <= frame < start + count or value & ~mask:
            raise ValueError("invalid event or frame")
        previous = frame
        if address == 0x4488 and index == 0 and pc == 0x342:
            if frame != start or mask != 65535 or value != phase:
                raise ValueError("invalid fixture phase")
        elif (pc, address, mask) == (0xd12, 0x4020, 0xff00):
            if pending or frame != start + seen:
                raise ValueError("missing or duplicate input read")
            pending = True
            seen += 1
        elif (pc, address, mask) == (0x6d2, 0x448a, 65535):
            if not pending or frame != start + seen - 1 or value != ((irq + seen) & 65535):
                raise ValueError("unpaired input counter")
            pending = False
        elif (pc, address, mask) == (0xab7c, 0x4488, 65535):
            if pending or value != ((phase + len(updates) + 1) & 65535):
                raise ValueError("unexpected fight update")
            updates.append(seen)
        elif address == 0x4008 and mask in (255, 0xff00, 65535):
            if pending:
                raise ValueError("timer inside controller handler")
            timers.append((len(updates), pc, mask, value))
            polls.append(seen)
        else:
            raise ValueError("unexpected event")
    if pending or seen != count or not updates or not timers:
        raise ValueError("incomplete clock trace")
    return Timeline(phase & 1, tuple(updates), tuple(timers), tuple(polls))


def timer_offsets(first, second):
    """Return every changed input boundary. Never discard or re-time a write."""
    if first.parity != second.parity or first.update_polls != second.update_polls:
        raise ValueError("different update order or schedule")
    if first.timer_writes != second.timer_writes:
        raise ValueError("different timer writes per fight update")
    return [(i, a, b) for i, (a, b) in enumerate(
        zip(first.timer_polls, second.timer_polls, strict=True)) if a != b]
