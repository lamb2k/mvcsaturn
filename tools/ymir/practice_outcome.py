"""Compare paired MVC2231 update snapshots beyond the last routed input.

Independent of Stop ordering and input qualification. Check capture hashes
and choose the two observation windows before comparing. Never trim a
window to the first equal prefix.
"""
from itertools import pairwise

from fight_entry import opening_words

HEALTH = tuple(range(0x3270, 0x4000, 0x400))
UPDATE, TIMER, SEED, IRQ = 0x4488, 0x4008, 0x4494, 0x448a


def checkpoints(lines, first, last, *, first_irq):
    """Select a closed field range, cross-checking both update probe sites."""
    if not 0 < first <= last or not 0 <= first_irq <= 65535:
        raise ValueError("invalid field range")
    pairs = []
    pending = None
    prev = 0
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            raise ValueError("partial observation")
        field = int(parts[0])
        if field < prev:
            raise ValueError("reordered capture")
        prev = field
        if not first <= field <= last:
            continue
        pc = int(parts[1], 16)
        if pc not in (0x60497c0, 0x604607c):
            continue
        row = (field, *(int(v, 16) for v in parts[1:]))
        if row[2] != 0x2f86:
            raise ValueError("unexpected linked probe")
        w = opening_words(row)
        if w[0x4104] != 8:
            raise ValueError("window crosses a fight boundary")
        state = {k: v for k, v in w.items() if 0x3000 <= k < 0x4000 or
                 k in (UPDATE, TIMER, SEED, IRQ)}
        if pc == 0x60497c0:
            if pending is not None:
                raise ValueError("missing second probe")
            pending = field, state
        else:
            if pending != (field, state):
                raise ValueError("unpaired or conflicting probes")
            if not pairs and state[IRQ] != (first_irq+1) % 65536:
                raise ValueError("missing first routed update")
            if pairs and (state[UPDATE]-pairs[-1][1][UPDATE]) % 65536 != 1:
                raise ValueError("discontinuous update counter")
            pairs.append(pending)
            pending = None
    if not pairs or pending is not None or pairs[-1][0] != last:
        raise ValueError("missing terminal update")
    return pairs


def health_changes(rows):
    """Include recoveries and inactive slots. A change need not be a hit."""
    return [(index, field, k, old[k], new[k])
            for index, ((_, old), (field, new)) in enumerate(pairwise(rows), 1)
            for k in HEALTH if old[k] != new[k]]


def compare(take, playback):
    """Report every observed mismatch by address and retain unpaired tails."""
    if not take or not playback:
        raise ValueError("missing phase")
    n = min(len(take), len(playback))
    differences = {}
    first_health = None
    for i, ((f, x), (g, y)) in enumerate(zip(take, playback)):
        if x.keys() != y.keys() or len(x) != 84:
            raise ValueError("incompatible snapshots")
        for k in x:
            if k == UPDATE:
                continue
            a, b = x[k], y[k]
            if k == IRQ:
                a = (a-take[0][1][IRQ]) % 65536
                b = (b-playback[0][1][IRQ]) % 65536
            if a == b:
                continue
            record = differences.setdefault(k, dict(first=i, count=0, fields=(f, g),
                                                    values=(a, b)))
            record["count"] += 1
            if k in HEALTH and first_health is None:
                first_health = i
    return dict(paired=n, unpaired=(len(take)-n, len(playback)-n),
                changes=(health_changes(take), health_changes(playback)),
                first_health=first_health, differences=differences)
