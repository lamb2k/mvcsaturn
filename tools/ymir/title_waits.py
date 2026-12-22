"""Measure pad service and masked ROM fills around the first observed Start.

Use wait539.tsv from the pinned 457037 diagnostic. Addresses must be
revalidated for other images. Field gaps count pad service entries, not pad
hardware samples or display changes. The Start anchor is the first asserted
P1 Start bit in the flip sample, not the physical button press.
"""
from collections import Counter

PAD, FLIP, DELIVER = 0x601DB24, 0x6023404, 0x60190E8
ENTRY, REQUEST, DONE = 0x6015BEC, 0x6015C46, 0x6015C76
PUBLISH = 0x601DB18


def selection_pad(lines):
    """Recover P1 pad levels by delivered interrupt for a diagnostic replay.

    Mirrors saturn/rt/pad.c map_pad. The EEPROM bit remains game-owned.
    Reject inputs outside the original single-pad mapping.
    """
    masks = ((0x8000, 0x4000, 0x2000, 0x1000, 64, 32, 16),
             (0x400, 0x100, 0x200), (0x800, 8))
    result = {}
    for gf, row in selection(lines)["samples"].items():
        ports = row[3:6]
        if any(~v & mask for v, mask in zip(ports, (0xff80, 0xfff8, 0xeefe))):
            raise ValueError("unmapped pad input")
        raw = 0xffff
        for word, bits, keys in zip(ports, (range(7), range(3), (8, 12)), masks):
            for bit, key in zip(bits, keys):
                if not word & (1 << bit):
                    raw &= ~key
        result[gf] = raw
    return result


def check_publish(lines, expected, first, last):
    """Check every raw publication over a closed interrupt interval."""
    want = first
    if first > last:
        raise ValueError("empty publication interval")
    for line in lines:
        r = tuple(map(int, line.split()))
        if len(r) != 17:
            raise ValueError("invalid publication trace")
        if r[2] == PUBLISH and first <= r[1] <= last:
            if r[1] != want or expected.get(want) != (r[13] & 0xffff):
                raise ValueError(f"unexpected pad at interrupt {want}")
            want += 1
    if want != last + 1:
        raise ValueError("incomplete publication trace")


def measure(lines, before=96, after=54):
    if min(before, after) <= 0:
        raise ValueError("empty window")
    pads, flips, forced, reads, deliveries = [], [], [], [], []
    last = -1
    pending = request = start = None
    for line in lines:
        r = tuple(map(int, line.split()))
        if len(r) != 17 or r[0] < last:
            raise ValueError("truncated or unordered title trace")
        last = field = r[0]
        pc = r[2]
        if pc == PAD:
            pads.append(field)
        elif pc == FLIP:
            if flips and r[1] != flips[-1][1] + 1:
                raise ValueError("missing or duplicate interrupt")
            flips.append((field, r[1]))
            if start is None and not r[6] & 256:
                start = field
        elif pc == DELIVER:
            deliveries.append(r[1])
            if r[14] not in (0, 1):
                raise ValueError("invalid forced interrupt flag")
            if r[14]:
                forced.append(field)
        elif pc == ENTRY:
            if pending is not None or not 0 <= r[13] < 1024 or not 0 <= r[14] < 64:
                raise ValueError("invalid fill entry")
            pending = (field, 3*r[13] + r[14]//32)
        elif pc == REQUEST:
            if (pending is None or request is not None or r[10] != 1
                    or r[11] != 8192 + pending[1]):
                raise ValueError("unexpected sector request")
            request = r[11]
        elif pc == DONE:
            if request is None or r[10] != 2 or r[11] != request:
                raise ValueError("unmatched completion")
            reads.append((*pending, field))
            pending = request = None
    if pending is not None or start is None:
        raise ValueError("unfinished fill or absent Start")

    if not deliveries or deliveries != list(range(deliveries[0], deliveries[-1]+1)):
        raise ValueError("missing or duplicate delivery")
    if deliveries[0] > next(g for f, g in flips if f == start):
        raise ValueError("late delivery trace")

    def window(lo, hi):
        # Include the crossing gap even when one endpoint lies outside.
        if not pads or pads[0] > lo or pads[-1] < hi or flips[0][0] > lo or flips[-1][0] < hi:
            raise ValueError("incomplete window")
        gaps = [(b-a, a, b) for a, b in zip(pads, pads[1:]) if a < hi and b > lo]
        sectors = Counter(s for a, s, b in reads if lo <= a < hi)
        return dict(worst_poll_gap=max(gaps), polls=sum(lo <= f < hi for f in pads),
                    flips=sum(lo <= f < hi for f, _ in flips),
                    forced=sum(lo <= f < hi for f in forced), sectors=dict(sectors),
                    fill_field_deltas=sum(max(0, min(b, hi)-max(a, lo)) for a, _, b in reads))
    return dict(start=start, before=window(start-before, start), after=window(start, start+after))


def selector_draw(samples, call, table, *, first_index=1, teams=None):
    """Join a verified c50c call to the first schedule write in a P1 opening.

    samples are (bot index, field, game count, pad, ff4080 word, ff4494).
    Supply the complete selection through the last observed write, with no
    counter wrap. Set first_index from the independent selection boundary.
    For a split write, teams maps each sample index to the two fighter IDs.
    Check both copies of each ID in the trace reader before joining.
    Distances are forward steps consistent with the endpoints.
    Equal states and overwritten or nested draws cannot prove a call count.
    """
    from irq_events import next_random

    def distance(a, b):
        # The positive generator has period 32748. Keep the search local.
        for n in range(65):
            if a == b:
                return n
            a = next_random(a)
        raise ValueError("unexplained seed change near selection")

    before = hit = None
    for index, field, count, pad, key, seed in samples:
        if before is None and index != first_index:
            raise ValueError("missing selection prefix")
        if (index < 1 or field < 1 or not 0 <= count <= 65535 or
                not 0 <= pad <= 65535 or not 0 < seed < 32749):
            raise ValueError("invalid selection observation")
        if before:
            i, f, g, s = before
            if index != i+1 or field <= f or count <= g:
                raise ValueError("incomplete opening timeline")
        if hit is None and key != 0xff00:
            if (not before or not f < call["start"] <= call["commit"] <= field
                    or call["end"] < call["commit"]):
                raise ValueError("unbracketed selection")
            if not g <= call["counter"] <= count:
                raise ValueError("selector counter outside observations")
            draw = call["draw"]
            row = draw & 31
            if (not 0 < call["seed"] < 32749 or next_random(call["seed"]) != draw
                    or row != call["row"] or key != row << 8
                    or tuple(call["team"]) != table[row][0]):
                raise ValueError("wrong selector draw, row or fighters")
            steps = distance(s, call["seed"]), 1, distance(draw, seed)
            if sum(steps) != distance(s, seed):
                raise ValueError("inconsistent seed path")
            hit = dict(index=index, fields=(f, field), counters=(g, count),
                       row=row, steps=steps, counter=call["counter"], draw=draw)
            if teams is None:
                if call["end"] > field:
                    raise ValueError("missing split team evidence")
                return hit
            old = teams.get(i)
            if old is None or len(old) != 2 or old == tuple(call["team"]):
                raise ValueError("missing prior opponent pair")
        if hit is not None:
            if key != hit["row"] << 8:
                raise ValueError("schedule changed before team write")
            if field < call["end"]:
                if teams.get(index) != old:
                    raise ValueError("unexpected intermediate team")
            else:
                if teams.get(index) != tuple(call["team"]):
                    raise ValueError("missing team at selector return")
                return dict(hit, team_index=index, team_fields=(f, field))
        before = index, field, count, seed
    raise ValueError("incomplete team write" if hit else "missing schedule write")


def selector_delta(control, trial):
    """Test one extra random step per extra game count at the selector."""
    from irq_events import next_random

    delta = trial["counter"] - control["counter"]
    if abs(delta) > 64:
        raise ValueError("selection counters too far apart")
    a, b = (control, trial) if delta >= 0 else (trial, control)
    seed = a["draw"]
    for _ in range(abs(delta)):
        seed = next_random(seed)
    return dict(counter_delta=delta, consistent=seed == b["draw"])


def selection(lines):
    """Index selection544 flip samples through first fight entry.

    Report actual port edges with game interrupt and elapsed field. A changed
    interrupt can affect the CPU draw even when the field number matches.
    """
    samples = {}
    first = None
    entered = False
    previous = None
    edges = []
    for line in lines:
        row = tuple(map(int, line.split()))
        if len(row) != 8 or any(not 0 <= v <= 65535 for v in row[3:6]):
            raise ValueError("invalid selection sample")
        field, gf, mode = row[:3]
        if previous and (field < previous[0] or gf != previous[1]+1):
            raise ValueError("discontinuous selection")
        if first is None and not row[5] & 256:
            if not previous or mode != 0:
                raise ValueError("missing Start lead-in")
            first = gf
        if previous and previous[3:6] != row[3:6]:
            edges.append((gf, field, row[3:6]))
        samples[gf] = row
        if mode == 4:
            entered = True
        if mode == 8:
            if first is None or not entered:
                raise ValueError("missing selection")
            return dict(start=first, edges=edges, fight=gf, samples=samples)
        previous = row
    raise ValueError("no fight entry")


def selection_diff(control, trial):
    """Compare aligned interrupts and preserve separate fight entry identities."""
    a, b = selection(control), selection(trial)
    x, y = a["samples"], b["samples"]
    lo, hi = max(min(x), min(y)), min(a["fight"], b["fight"])
    if lo >= min(a["start"], b["start"]) or hi < max(a["start"], b["start"]):
        raise ValueError("incompatible selection windows")
    result = dict(start=(a["start"], b["start"]), fight=(a["fight"], b["fight"]),
                  partners=(x[a["fight"]][6], y[b["fight"]][6]))
    for label, index in (("mode", 2), ("ports", slice(3, 6)), ("partner", 6), ("rng", 7)):
        result["first_"+label] = next((g for g in range(lo, hi+1)
                                      if x[g][index] != y[g][index]), None)
    return result
