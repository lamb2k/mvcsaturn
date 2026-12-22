"""Replay 60-mode decisions in the MVC963 trace on the MVC950 link.

At 060235c6 R6/R7 are the sampled handoff and completion counters. R2
is the raw miss before the diagnostic changes the history input. The
later CMP/EQ still counts every busy decision in miss60. A field can
contain several game flips. The 30-mode branch is outside this trace.
"""
from collections import Counter


def check_recovery(costs, comparisons, *, armed):
    """Verify MVC976 clean-report comparisons, including resets after a miss.

    Start at a zero clean count in 30 mode. This link charges a penalty
    of 1000 for an over-budget report, larger than every recovery target.
    A switch clears the streak before the next 30-mode report.
    """
    rows = iter(comparisons)
    clean = 0
    last = (-1, -1)
    switches = []
    for report in costs:
        field, hand, need = (report[k] for k in ("field", "hand", "need"))
        if (field < last[0] or hand <= last[1] or report["clean"] != clean
                or report["took"] or need not in (60, 120, 240, 480)):
            raise ValueError("unexpected recovery report")
        last = field, hand
        if report["work"] - report["dec"]//2 > 3729:
            clean = 0
            continue
        clean += 1
        limit = 32 if armed and clean == 32 else need
        expected = field, hand, clean, need, limit, int(armed)
        if tuple(map(int, next(rows, "").split())) != expected:
            raise ValueError("wrong clean comparison")
        if clean >= limit:
            switches.append((field, hand))
            clean = 0
    if next(rows, None) is not None:
        raise ValueError("extra clean comparison")
    return switches


def verify(lines, start, end, *, distinct, minimum_lines=0):
    """Check a complete interval beginning and ending in automatic 30 mode.

    Supply the two boundary samples from pipeline.tsv keyed by PIPELINE.
    Reject partial excursions and missing decisions, including omitted
    successes. Keep the 32-decision history separate from raw counters.
    The independent MVC965 probe measures NTSC lines from the successful
    handoff decision, with field numbering advancing at VCNT 232.
    """
    if not 0 <= minimum_lines <= 263 or (distinct and minimum_lines):
        raise ValueError("invalid or combined vote policies")
    for r in (start, end):
        if (r["force"] or r["mode"] != 1 or r["hist"] or r["nmiss"]
                or r["down"] != 3 or r["win"] != 32):
            raise ValueError("need automatic 30-mode endpoints with a clean history")
    if end["field"] <= start["field"]:
        raise ValueError("empty field window")
    misses, hands = start["miss60"], start["hands60"]
    history = 0
    prev = active = last_sent = None
    episodes = []
    for line in lines:
        row = tuple(map(int, line.split()))
        if len(row) != 17 or min(row) < 0 or max(row) > 0xffffffff:
            raise ValueError("invalid decision")
        (field, vcnt, game, flip, hand, done, age, hist, nmiss, raw, sent,
         vote, armed, last, busy, shifted, op) = row
        if (not start["field"] <= field < end["field"] or vcnt >= 263 or
                game > 65535 or not start["flips"] < flip <= end["flips"] or
                op != 0x252b or armed != int(distinct or bool(minimum_lines))):
            raise ValueError("wrong window, probe or policy")
        if (hand-done not in (0, 1) or busy != hand-done or
                age != flip-last or not age or not start["handed"] <= hand <= end["handed"]):
            raise ValueError("invalid sampled handoff")
        now = field, (vcnt-232) % 263
        if prev and (prev[0] > now or prev[1] >= flip or prev[2] > hand):
            raise ValueError("reversed decision")
        if active is None:
            if busy or (prev and flip == prev[1]+1):
                raise ValueError("invalid return to 60")
            active = dict(first=flip, late=Counter(), suppressed=[])
        elif (flip != prev[1]+1 or hand != prev[2]+1-prev[3] or
              last != (prev[4] if prev[3] else prev[1])):
            raise ValueError("skipped decision or unexpected handoff")
        if (hist != history or nmiss != history.bit_count() or
                shifted != (history << 1) & 0xffffffff or (raw, sent) != (misses, hands)):
            raise ValueError("history or counters disagree")
        stamp = field * 263 + now[1]
        if not busy:
            last_sent = stamp
        expected = int(busy and stamp - last_sent >= minimum_lines and
                       (not distinct or hand not in active["late"]))
        if vote != expected:
            raise ValueError("incorrect history input")
        if busy:
            active["late"][hand] += 1
            if not vote:
                active["suppressed"].append((field, game, flip, hand))
        misses += busy
        hands += 1-busy
        history = shifted | vote
        prev = now, flip, hand, busy, last
        if history.bit_count() == 3:
            active.update(last=flip, field=field)
            episodes.append(active)
            active = None
            history = 0
    if (active is not None or (misses, hands) != (end["miss60"], end["hands60"]) or
            any(end[k]-start[k] != len(episodes) for k in ("to30", "to60"))):
        raise ValueError("incomplete cadence trace")
    return episodes
