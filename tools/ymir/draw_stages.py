"""MVC969 passive SH-2 draw stages for the MVC950 diagnostic link.

The final event precedes the store to gfx_done. A successful plot starts
VDP1 work. Neither that event nor software acknowledgement proves scanout.
Durations are NTSC scanlines, inclusive of any nested driver calls.
"""
from collections import defaultdict
import csv

from loader_window import audit


SITES = (
    ("wait", 0x60a3fd4, 0x2f86),
    ("setup", 0x602471e, 0x2008),
    ("objects", 0x60a3e80, 0x5144),
    ("poll1", 0x6025014, 0xd22d),
    ("late", 0x6025032, 0xd827),
    ("palette", 0x6025068, 0xd61e),
    ("poll2", 0x6025162, 0xd277),
    ("scroll", 0x602517c, 0xd671),
    ("end", 0x60a3edc, 0x9102),
    ("plot", 0x60a4068, 0x2f86),
    ("commit", 0x6025212, 0x61b0),
    ("account", 0x6025274, 0xdc44),
    ("done", 0x6025308, 0x2bc2),
)
SERVICE = {0x60a3fd4: 0x602471e, 0x60a3e80: 0x6024778,
           0x60a3edc: 0x60251ea, 0x60a4068: 0x6025212}


def stamp(field, line):
    if field < 0 or not 0 <= line < 263:
        raise ValueError("invalid NTSC clock")
    return field * 263 + (line - 232) % 263


def loader_calls(lines, first, stop):
    """Yield complete calls overlapping [first, stop) in field units."""
    lines = list(lines)
    audit(lines, first, stop)
    owner = pending = None
    previous = -1
    for row in csv.DictReader(lines, delimiter=" "):
        field, line, op = (int(row[k]) for k in ("field", "line", "op"))
        now = stamp(field, line)
        if now < previous or (previous < 0 and field > first):
            raise ValueError("bad loader coverage")
        previous = now
        if field >= stop and pending is None:
            return
        if row["state"] == "begin":
            if op == 0:
                owner = row["name"]
            pending = now, op, int(row["pr"])
        else:
            if not pending or pending[1:] != (op, int(row["pc"])) or row["state"] != "end":
                raise ValueError("wrong return")
            # audit() stops at the first endpoint field, even if the
            # operation covering the last lines only returns later.
            if op not in (2, 6) and int(row["result"]) < 0:
                raise ValueError("failed loader call")
            if now > first * 263:
                if not owner:
                    raise ValueError("unknown loader owner")
                yield pending[0], now, owner, op
            pending = None
            if op == 2:
                owner = None
            if field >= stop:
                return
    raise ValueError("missing loader tail")


def stages(service, draw, first_hand, last_hand):
    """Yield hand, timestamps, and new plot serial (None on abandonment)."""
    if not 0 < first_hand <= last_hand:
        raise ValueError("empty draw range")
    events = defaultdict(dict)
    for source, width in ((service, 10), (draw, 15)):
        previous = (-1, -1)
        for line in source:
            row = tuple(map(int, line.split()))
            if width == 10 and len(row) == 20 and row[2] in (0x249913c, 0x2499880):
                continue  # Separate sound markers in service947.
            if len(row) != width:
                raise ValueError("bad marker width")
            field, vcnt, pc, op = row[:4]
            hand, done = row[8:10] if width == 10 else row[4:6]
            if not first_hand <= hand <= last_hand:
                continue
            t = stamp(field, vcnt)
            if (hand, t) < previous or done != hand-1 or pc in events[hand]:
                raise ValueError("duplicate or unordered draw")
            previous = hand, t
            if width == 10:
                if SERVICE.get(pc) != row[4] or row[5] != 0x60e7844:
                    raise ValueError("unexpected driver call")
            elif pc in SERVICE or row[13] != 1 or row[10]-row[11] not in (0, 1):
                raise ValueError("bad synchronized plot")
            events[hand][pc] = row
    previous, serial = -1, None
    for hand in range(first_hand, last_hand+1):
        markers = events[hand]
        if len(markers) != len(SITES):
            raise ValueError("incomplete draw")
        times = {}
        for name, pc, op in SITES:
            row = markers.get(pc)
            if not row or row[3] != op:
                raise ValueError("wrong draw site")
            times[name] = now = stamp(*row[:2])
            if now < previous:
                raise ValueError("reversed stage")
            previous = now
        setup, plot, done = (markers[pc] for pc in (0x602471e, 0x6025212, 0x6025308))
        if (setup[7] != 1 or plot[7] not in (0, 1) or
                (serial is not None and setup[10] != serial) or
                plot[10] != setup[10]+plot[7] or
                (not plot[7] and plot[10] == plot[11]) or
                done[10] != plot[10] or done[8:10] != (0x260e9c64, hand)):
            raise ValueError("inconsistent plot or wrong completion store")
        serial = plot[10]
        yield hand, times, serial if plot[7] else None


def partition(times, calls):
    """Split each stage into loader call time and remaining elapsed lines."""
    result = {}
    calls = tuple(calls)
    previous = -1
    for start, stop, _, _ in calls:
        if start < previous or stop < start:
            raise ValueError("overlapping or reversed loader calls")
        previous = stop
    items = list(times.items())
    for (name, left), (_, right) in zip(items, items[1:]):
        if right < left:
            raise ValueError("reversed stage")
        overlap = defaultdict(int)
        for start, stop, owner, op in calls:
            span = min(stop, right) - max(start, left)
            if span > 0:
                overlap[owner, op] += span
        result[name] = right-left-sum(overlap.values()), dict(overlap)
    return result


def check_draw_polls(lines, *, armed):
    """Audit optional in-draw request tests on the MVC950 link.

    R0 holds the result used by cmp/eq #1. A zero defers the poll only.
    Each following sat_draw_polls sample verifies the prior decision.
    Late-wait and idle service do not increment that counter.
    """
    sites = {0x6024d80: "objects", 0x6025026: "poll1", 0x6025170: "poll2"}
    last = previous = -1
    count = None
    for line in lines:
        field, vcnt, pc, hand, done, late, polls, prior, enabled, r0 = map(int, line.split())
        now = stamp(field, vcnt)
        if (pc not in sites or now < previous or hand < last or hand < 1 or
                (pc == 0x6025170 and late != hand) or
                done != hand-1 or late not in (done, hand) or enabled != int(armed)):
            raise ValueError("unexpected poll site, handoff or policy")
        if hand != last:
            accepted, ready, phase = 0, False, 0
        if pc < phase or (pc == phase and pc != 0x6024d80) or (ready and late != hand):
            raise ValueError("reversed draw or palette")
        ready = late == hand
        take = int(not (armed and accepted and ready))
        if prior != accepted or r0 != take or polls < 0 or (count is not None and polls != count):
            raise ValueError("incorrect poll decision or counter")
        accepted += take
        count = polls + take
        last, previous, phase = hand, now, pc
        yield dict(hand=hand, time=now, stage=sites[pc], ready=ready, deferred=not take)
    if count is None:
        raise ValueError("no poll decisions")


def recovery_streak(costs):
    """Replay one uninterrupted 30-mode report sequence at stock thresholds.

    Stop each hypothetical path at its first switch. Later timings would
    require another run. Zero decode is an optimistic bound on that work.
    """
    paths = ("actual", "hold_only", "zero_decode", "both")
    peaks = dict.fromkeys(paths, 0)
    switches = dict.fromkeys(paths)
    previous = None
    for c in costs:
        work, dec, credit = c["work"], c["dec"], c["credit"]
        if (c["took"] or not 0 <= dec <= work or not 0 <= credit <= work
                or not 0 <= c["clean"] < c["need"] or c["need"] not in (60, 120, 240, 480)):
            raise ValueError("invalid unmodified cost")
        if previous is None:
            streak = dict.fromkeys(paths, c["clean"])
        elif (c["hand"] != previous["hand"]+1 or c["field"] < previous["field"]
              or c["need"] != previous["need"] or switches["actual"] is not None
              or c["clean"] != streak["actual"]):
            raise ValueError("discontinuous cadence streak")
        for key, discount in zip(paths, (dec//2, dec//2+credit, dec, dec+credit)):
            if switches[key] is not None:
                continue
            streak[key] = streak[key]+1 if work-discount <= 3729 else 0
            peaks[key] = max(peaks[key], streak[key])
            if streak[key] >= c["need"]:
                switches[key] = c["field"]
        previous = c
    if previous is None:
        raise ValueError("missing cadence reports")
    return dict(need=previous["need"], peak=peaks, first_switch=switches)


def hold_costs(lines, *, armed):
    """Reconstruct the MVC974 observer's hold-only cost adjustment.

    A deliberate hold must name the same finished serial as the slave's
    wait. Time only their intersection, ending before the master writes
    shown. Never carry an allowance across a failed or subsequent plot.
    """
    gate = wait = ack = completed = None
    previous = -1
    for index, line in enumerate(lines):
        row = tuple(map(int, line.split()))
        if len(row) != 23 or min(row) < 0 or max(row) > 0xffffffff:
            raise ValueError("invalid hold trace")
        (field, vcnt, pc, serial, shown, hold, since, gated, sent, done, frt,
         _, _, _, _, _, _, value, took, trial, dec, clean, need) = row
        now = stamp(field, vcnt)
        if (now < previous or frt > 65535 or trial != int(armed) or
                serial-shown not in (0, 1) or sent-done not in (0, 1)):
            raise ValueError("inconsistent clock, policy or queue")
        previous = now
        if pc != 0x6023878 and took:
            raise ValueError("unexpected adjustment")
        if pc == 0x60a3fae:  # Master holds a finished plot for one more field.
            if serial != shown+1 or hold != 2 or since != 1 or gate:
                raise ValueError("unexpected gate")
            gate = serial, now, frt, gated, index
        elif pc == 0x60a40d0:  # First slave wait_shown timer sample.
            if wait or sent != done+1:
                raise ValueError("nested plot")
            wait = serial, now, frt, sent, shown, index
            ack = None
        elif pc == 0x60a3f54:  # Master about to write shown.
            if serial != shown+1 or (gate and (gate[0] != serial or gated != gate[3]+1)):
                raise ValueError("unmatched acknowledgement")
            if (gate and wait and wait[0] == serial and wait[4] == shown
                    and hold == 2 and since == 2):
                # Within one scanline both CPUs can hit their probes.
                # The observer resets the timer on the later event.
                start = wait if wait[-1] > gate[-1] else gate
                if now-start[1] <= 264:
                    elapsed = (frt-start[2]) & 0xffff
                    if elapsed > 3800:
                        raise ValueError("implausible gate time")
                    ack = serial, elapsed
            gate = None
        elif pc == 0x6025212:  # Slave returned from sat_v1_plot.
            if (not wait or sent != wait[3] or value not in (0, 1)
                    or serial != wait[0]+value):
                raise ValueError("missing or inconsistent plot")
            credit = ack[1] if value and ack and ack[0] == shown == serial-1 else 0
            completed = sent, credit
            wait = ack = None
        elif pc == 0x6023878:  # Master estimates 60-mode cost.
            if sent != done or hold != 2:
                raise ValueError("unexpected report")
            credit = completed[1] if completed and sent == completed[0] else 0
            if credit > value or took != (credit if armed else 0):
                raise ValueError("unverified hold allowance")
            completed = None
            yield dict(field=field, hand=sent, work=value, dec=dec, clean=clean,
                       need=need, credit=credit, took=took)
        else:
            raise ValueError("unexpected event site")
