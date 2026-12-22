"""Match MVC2017 selection polls to the game queue on the two measured links.

Only for ordinary two-pad requests, starting and ending with an empty queue.
Polls are numbered by the external controller callback, independently of fields.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Poll:
    number: int  # Request issued while consuming the previous response
    field: int
    source_field: int | None  # First response predates this capture
    raw: int
    counter: int  # Game counter receiving the previous request's word
    delivery_field: int


def check_polls(events, fields, *, home):
    """fields maps consecutive field numbers to integer trace rows, including
    one field immediately before the interval. No controller overrides.
    """
    if len(fields) < 2 or not events:
        raise ValueError("empty window")
    first = min(fields)
    if max(fields) - first + 1 != len(fields):
        raise ValueError("gap in field trace")
    tick, write, enqueue, irq = ((0x601dafa, 0x601dbca, 0x6018fde, 0x60190b0)
                                 if home else (0x601daf6, 0x601db4c, 0x6019054, 0x60190ac))
    publish = 0x601d9d4
    commands = [(0x20100001, 0), (0x20100003, 10), (0x20100005, 240),
                (0x20100063, 1), (0x2010001f, 16)]
    op = {tick: 0xd13e if home else 0x6422, enqueue: 0x2a12 if home else 0x2812,
          irq: 0x2f86, publish: 0x2f86}
    op.update({write + 6*i: 0x2120 if home else 0x2130 for i in range(5)})
    base = fields[first]
    if base['iq'] or base['poll1'] != base['poll2'] or base['poll1'] < 0:
        raise ValueError("invalid starting state")
    head, number, prior = base['iq_h'], base['poll1'], base['raw']
    for field in range(first + 1, max(fields) + 1):
        row = fields[field]
        if row['poll1'] != row['poll2'] or row['poll1'] < fields[field-1]['poll1']:
            raise ValueError("inconsistent callback totals")
    request_fields = {}
    pending = []
    result = []
    stage = 0
    read = None
    previous = first + 1
    for row in events:
        if len(row) != 15:
            raise ValueError("malformed event")
        field, pc, opcode, delay, gf, h, n, raw, front, current, r0, r1, r2, r3, r4 = row
        if field < previous or field not in fields or delay or op.get(pc) != opcode:
            raise ValueError("unexpected field or instruction")
        previous = field
        if pc == publish:
            if (read is None or h != head or n != len(pending) or
                    (gf, current, r4) != (read[0], read[1], read[1])):
                raise ValueError("wrong publication")
            read = None
            continue
        if read is not None or h != head or n != len(pending):
            raise ValueError("unexpected queue state")
        if pc == irq:
            if not pending:
                raise ValueError("delivery without enqueue")
            index, value = pending.pop(0)
            if front != value or (result and result[-1].counter + 1 != gf):
                raise ValueError("wrong queue word or counter")
            result.append(Poll(index, request_fields[index], request_fields.get(index-1),
                               value, gf, field))
            read = gf, value
            head += 1
        elif stage == 0:
            if pc != tick or r0 & 1:
                raise ValueError("expected ready controller poll")
            stage = 1
        elif stage <= 5:
            if (pc != write + (stage-1)*6 or
                    (r1, (r2 if home else r3) & 255) != commands[stage-1]):
                raise ValueError("wrong controller request")
            if stage == 5:
                number += 1
                if not all(fields[field-1][k] < number <= fields[field][k]
                           for k in ('poll1', 'poll2')):
                    raise ValueError("request outside callback field")
                request_fields[number] = field
            stage += 1
        else:
            if (pc != enqueue or n >= 4 or r0 != 4*((h+n) & 3) or
                    r1 != n+1 or r2 != 0x60dfc50 or raw != r3 or raw != prior):
                raise ValueError("wrong response or queue slot")
            pending.append((number, raw))
            source = fields[request_fields[number]]
            prior = source['pad1'] | (source['pad2'] << 16) | 0x70007
            stage = 0
    end = fields[max(fields)]
    if (stage or read or pending or not result or end['iq'] or end['iq_h'] != head
            or end['raw'] != result[-1].raw
            or number != end['poll1'] or number != end['poll2']):
        raise ValueError("incomplete poll window")
    return result


def matched_selection(reference, trial, start, stop):
    """Compare an inclusive counter range. Capture boundaries may differ.

    Each input must come from a continuous deliveries() window. Limit this
    comparison to selection, before any controller takeover or counter wrap.
    """
    if not 0 <= start <= stop <= 65535:
        raise ValueError("invalid selection bounds")

    def window(samples):
        rows = [s for s in samples if start <= s.counter <= stop]
        if len(rows) != stop - start + 1 or any(
                s.counter != start+i or s.head != rows[0].head+i
                for i, s in enumerate(rows)):
            raise ValueError("missing or reordered selection samples")
        return rows

    a, b = window(reference), window(trial)
    for x, y in zip(a, b):
        if (x.head, x.raw, x.held) != (y.head, y.raw, y.held):
            raise ValueError(f"selection differs at counter {x.counter}")
    return len(a)
