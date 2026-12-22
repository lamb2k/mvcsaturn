"""Compare two early timing.tsv traces without merging same-field events.

The caller must verify the image, trace hashes and matching observer
outputs. This is a diagnostic, not admission of a replay or a speed trial.
"""
from collections import Counter


def index(rows, first, last):
    """Keep all callbacks, and mark the last publication before a boundary."""
    frames, publications, events = {}, {}, []
    serial = 0
    field = first - 1
    for i, row in enumerate(rows, 1):
        if len(row) != 15 or any(type(v) is not int or not 0 <= v < 2**32 for v in row):
            raise ValueError("invalid timing observation")
        seq, f, line, kind, pc, level, ordinal, sp, sr, gf, tick, task, irq, *_ = row
        if (seq != i or ordinal < serial or line > 511 or gf > 65535 or tick > 65535
                or irq > 1 or kind not in (2, 4, 5, 6, 7, 8, 9)
                or level != (15 if kind == 2 else 0)):
            raise ValueError("invalid clock or event")
        if kind == 6:
            if f != field + 1:
                raise ValueError("missing or repeated boundary")
            frames[f] = row
            field = f
        elif f != field or f < first:
            raise ValueError("event outside current field")
        else:
            events.append((f, kind, gf, tick))
            if kind == 9:
                publications[f] = row
        serial = ordinal
    if field != last or first >= last:
        raise ValueError("incomplete sample range")
    return frames, publications, events


def compare(left, right, first, last, through):
    """Require matched event clocks through the *preceding* field."""
    if not first < through <= last:
        raise ValueError("invalid comparison endpoint")
    a, p, x = index(left, first, last)
    b, q, y = index(right, first, last)
    x = [v for v in x if v[0] < through]
    if not x or x != [v for v in y if v[0] < through]:
        raise ValueError("event sequence or sampled clocks differ")
    counts = Counter(v[1] for v in x)
    if not counts[9] or counts[7] != counts[8] or counts[8] != counts[9]:
        raise ValueError("unmatched queue records")
    if counts[2] == 0 or counts[2] != counts[4] or counts[4] != counts[5]:
        raise ValueError("unmatched interrupt records")
    if [v[1] for v in x if v[1] in (2, 4, 5)] != [2, 4, 5] * counts[2]:
        raise ValueError("interrupt order")
    if [v[1] for v in x if v[1] in (8, 9)] != [8, 9] * counts[9]:
        raise ValueError("publication order")
    depth = 0
    for _, kind, _, _ in x:
        depth += (kind == 7) - (kind == 8)
        if depth < 0:
            raise ValueError("delivery before enqueue")
    differences = []
    for f in range(first, through + 1):
        if a[f][9] == b[f][9]:
            continue
        if f-1 not in p or f-1 not in q:
            raise ValueError("no preceding publication")
        steps = tuple((r[f][9] - prev[f-1][9]) % 65536 for r, prev in ((a, p), (b, q)))
        if sorted(steps) != [0, 1]:
            raise ValueError("difference exceeds one publication step")
        differences.append(dict(field=f, steps=steps, in_irq=(a[f][12], b[f][12]),
                                callbacks=(a[f][6]-p[f-1][6], b[f][6]-q[f-1][6])))
    return dict(events=counts, differences=differences)


def check_changes(rows, changes, first, last):
    """Reconstruct raw counts from changes between adjacent instruction callbacks.

    Boundary and interrupt callbacks observe the state after 'ordinal'
    instructions. Instruction callbacks observe it before that instruction.
    A final change after the last boundary cannot be checked against that
    boundary, so use only complete intervals. The high byte can change
    before the low byte at a carry. Keep that transient word in the trace.
    This checks timing and word progression, not instruction decoding.
    """
    frames, _, _ = index(rows, rows[0][1], rows[-1][1])
    if first not in frames or last not in frames or first >= last:
        raise ValueError("incomplete boundaries")
    start, stop = frames[first][6], frames[last][6]
    if start >= stop:
        raise ValueError("empty instruction window")
    changes = list(changes)
    previous = start
    carry = None
    for change in changes:
        if len(change) != 13 or any(type(v) is not int or not 0 <= v < 2**32 for v in change):
            raise ValueError("invalid change record")
        at, field, line, pc, op, old, new, rn, rm, r0, irq, after, next_pc = change
        if (not previous < at <= stop or not first <= field < last or
                not frames[field][6] < at <= frames[field+1][6] or
                line > 511 or op > 65535 or irq > 1 or old > 65535 or
                new > 65535 or not field <= after <= field+1 or
                (after != field) != (at == frames[field+1][6])):
            raise ValueError("invalid change order or counter step")
        if carry is not None:
            if old != carry or new != (carry & 0xff00):
                raise ValueError("unfinished low byte")
            carry = None
        elif old & 255 == 255 and new == (old + 256) % 65536:
            carry = new
        elif new != (old+1) % 65536:
            raise ValueError("counter did not advance by one")
        previous = at
    if carry is not None:
        raise ValueError("truncated carry")
    pos = 0
    value = frames[first][9]
    for row in rows:
        if row[1] < first:
            continue
        ordinal = row[6] - int(row[3] not in (2, 6))
        while pos < len(changes) and changes[pos][0] <= ordinal:
            if changes[pos][5] != value:
                raise ValueError("discontinuous changes")
            value = changes[pos][6]
            pos += 1
        if row[9] != value:
            raise ValueError(f"change disagrees with event {row[0]}")
        if row[1] == last:
            break
    if pos != len(changes):
        raise ValueError("unconsumed change")
    return pos
