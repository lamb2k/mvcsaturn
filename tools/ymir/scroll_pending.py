"""Host replay of foreground coverage before the MvC ST00 gate publishes.

Requires a drained initial foreground map and the fixed stage layout.
Use applied captures only as a separate oracle after making predictions.
"""
import struct

from scroll_layers import exposed_quadrants, foreground
from scroll_view import visible_quadrant


def pending_views(events, latch_rows, initial):
    """Replay all writes including repeated publication attempts in order."""
    if len(initial) != 32768:
        raise ValueError("incomplete initial foreground")
    shadow = bytearray(initial)
    rows = iter(latch_rows)
    writes = []
    expected = direct = None
    for event, crop in events:
        head = event[7]
        if expected is None:
            if head != event[8]:
                raise ValueError("initial gate not drained")
            expected, direct = head, event[10]
        if head != expected or direct != event[10]:
            raise ValueError("lost or bypassed map writes")
        if crop is None:
            addr, word = event[3:5]
            if addr < 32768:
                struct.pack_into(">I", shadow, addr, word)
            writes.append(event)
            expected += 1
            continue
        row = next(rows, ())
        if len(row) != 15 or tuple(row[:2]) != (event[0], event[3]):
            raise ValueError("missing or misordered register latch")
        if crop[2] != 0 or len(crop) != 120:
            raise ValueError("expected ST00 crop")
        yield event, crop, writes, tuple(row[2:14]), bytes(shadow)
        writes = []
    if writes or expected is None or next(rows, None) is not None:
        raise ValueError("incomplete gate or unmatched register latch")


def pending_effects(crop, registers, shadow, table, effects):
    """Return full and conservative display-order sets, plus fallback flag."""
    x, y = crop[0] & 2047, crop[1] & 2047
    full = {4*i+j for i, word in enumerate(crop[3:]) if word >> 16 in effects
            for j in range(4) if visible_quadrant(4*i+j, x, y)}
    if not full:
        return full, full, False
    on, _, pa, pb, rx, ry, x0, y0, x1, y1, line, zoom = registers
    order = (pa & 7, (pa >> 8) & 7, pb & 7)
    if (on != 7 or line or zoom or (rx, ry) != (x, y)
            or sorted(order) != [1, 3, 5]):
        return full, full, True
    if order[2] == 5:
        return full, full, False
    layers = [foreground(shadow, table, i, sx, sy) if order[i] > order[2] else None
              for i, (sx, sy) in enumerate(((x0, y0), (x1, y1)))]
    # Repeating the single higher plane preserves its transparency mask.
    a, b = layers
    needed = exposed_quadrants(a if a is not None else b,
                               b if b is not None else a, x, y)
    return full, full & needed, False
