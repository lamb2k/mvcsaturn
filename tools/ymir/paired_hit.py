"""Ordered hit-window checks for the 17-column HOME caller trace format.

The caller supplies the site map and seed transition. No filesystem access.
Inputs are integer rows in observation order. Filter to one attempt before use.
"""
from typing import NamedTuple


class Sites(NamedTuple):
    update: int
    enter: int
    before: int
    after: int
    link: int
    irq: int
    pair: tuple[int, int]
    phase: int = 4
    enter_op: int = 0x2F86
    before_op: int = 0x65E2
    after_op: int = 0x7140


class Invalid(ValueError):
    """Reject contradictory evidence rather than silently skipping it."""


def check(condition, message):
    if not condition:
        raise Invalid(message)


class Sample(NamedTuple):
    field: int
    update: int
    gf: int
    seed: int
    hp: int


def anchor(row):
    return row[0], row[8], row[6], row[7]


def inspect(rows, left, right, slot, schema, advance):
    """Return ordered calls. None means insufficient coverage, never a match."""
    check(len(schema.pair) == 2 and len(set(schema.pair)) == 2 and schema.irq not in schema.pair, "ambiguous caller pair")
    check(len({schema.update, schema.enter, schema.before, schema.after}) == 4,
          "ambiguous observer sites")
    check(right.update == left.update + 1 and right.field >= left.field, "nonadjacent updates")
    check(right.hp < left.hp, "no health decrease")
    rows = tuple(tuple(row) for row in rows)
    check(all(len(row) == 17 for row in rows), "partial tail row")
    boundaries = []
    for sample in (left, right):
        matches = [i for i, r in enumerate(rows) if r[1] == schema.update and r[8] == sample.update]
        check(len(matches) <= 1, "duplicate checkpoint")
        if not matches:
            boundaries.append(None)
        else:
            check(anchor(rows[matches[0]]) == sample[:4], "disagreeing checkpoint")
            boundaries.append(matches[0])
    if None in boundaries:
        return None
    lo, hi = boundaries
    check(lo < hi, "reversed checkpoint order")
    window = rows[lo:hi + 1]
    check(all(r[3] == 0 and r[9] == schema.phase for r in window), "unexpected delay or phase")
    check(all(a[0] <= b[0] and a[6] <= b[6] and a[8] <= b[8]
              for a, b in zip(window, window[1:])), "nonmonotone window")
    seed = left.seed
    calls = []
    i = 1
    while i < len(window) - 1:
        r = window[i]
        check(r[7] == seed, "unobserved seed change")
        if r[1] != schema.enter:
            check(r[1] not in (schema.before, schema.after, schema.update), "orphan call or extra checkpoint")
            i += 1
            continue
        check(i + 2 < len(window) - 1, "truncated call")
        s, t = window[i + 1:i + 3]
        check(r[2] == schema.enter_op and r[5] == int(r[4] == schema.irq), "call type")
        check(tuple(s[1:5]) == (schema.before, schema.before_op, 0, schema.link) and
              tuple(t[1:5]) == (schema.after, schema.after_op, 0, schema.link), "broken call triple")
        check(r[5:7] == s[5:7] == t[5:7] and r[8:11] == s[8:11] == t[8:11],
              "call context changed")
        check(0 <= seed < 0x8000 and s[7] == seed, "draw input")
        seed = advance(seed)
        check(t[7] == seed == (t[16] & 65535), "draw result")
        if r[4] in schema.pair:
            check(r[13] == slot, "wrong fighter context")
        # Preserve duplicate callers and their order, including IRQ calls.
        calls.append((r[4], r[7], seed, r[8] - left.update, r[6] - left.gf))
        i += 3
    check(seed == right.seed, "unexplained endpoint")
    check(all(sum(c[0] == site for c in calls) == 1 for site in schema.pair),
          "missing or repeated candidate caller")
    return tuple(calls)


def compare(take, replay):
    if not take or not replay:
        return "incomplete"
    return "same calls" if take == replay else "different calls"


def assess(take, replay, bounds):
    """Compare observed rows. No claim about unseen drops, modifiers, or causation."""
    (a, b), (x, y) = bounds
    return {
        "calls": compare(take, replay),
        "equal_seed_bounds": (a.seed, b.seed) == (x.seed, y.seed),
        "hp_diff_before": x.hp - a.hp,
        "hp_diff_after": y.hp - b.hp,
        "change_diff": (y.hp - x.hp) - (b.hp - a.hp),
    }

