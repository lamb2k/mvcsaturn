"""Project controller fields against a captured first-fight queue.

MVC1659 records queue stores, not SMPC callbacks. Try the preceding store
field. When two stores share a field and the first is in the leading
vertical blank, test the previous held level for the second. The projection
must reproduce every actual publication in the window before it can suggest
any timing change. A match on held buttons doesn't identify the callback.
Changing a button can change the rest of the schedule. Verify on a fresh run.
"""
from bisect import bisect_right
import struct

from draw_stages import stamp
from ladder_controls import check_applied
from pad_delivery import ladder_history


def forced_windows(edges, calls, start, stop):
    """Join closed Ladder VBlank handlers to verified queued_publications.

    Only the forced, one-delivery-per-handler interval is supported.
    A return followed by its NOP and a second entry can span a field
    boundary before that second handler reaches the input load.
    """
    sites = (0x6014042, 0x60190ac, 0x60190c4, 0x6019056, 0x6014086)
    ops = (0x2fe6, 0x2f86, 0x033e, 0x0236, 0x002b)
    result = []
    last_tick = last_time = -1
    phase = 0
    for row in edges:
        tick, field, line, pc, op, delay, prev, prev_op, pr, sp, ip, sr, task, irq, gf, rng, hp, head, depth, r4, r5 = row
        now = stamp(field, line)
        if (tick <= last_tick or now < last_time or pc != sites[phase]
                or op != ops[phase] or delay):
            raise ValueError("unexpected handler sequence")
        if phase == 0:
            if sp % 4 or ip % 2 or irq or gf != start + len(result):
                raise ValueError("invalid interrupt entry")
            frame = sp, ip, sr, pr, task
            immediate = bool(result and tick == last_tick + 2)
            if immediate and (prev != 0x6014088 or prev_op != 9 or frame != prior_frame):
                raise ValueError("invalid return delay slot")
            call = calls.get(gf)
            if (not call or not call["forced"] or call["depth"] != 2 or not call["store"]
                    or call["age"] != 2 or stamp(*call["store"][:2]) > now
                    or (result and call["head"] != result[-1][1] + 1)):
                raise ValueError("missing forced input")
            entry = field, line
        advanced = int(phase >= 3)
        if (gf != start + len(result) + advanced or head != call["head"] + advanced
                or depth != (1, 2, 2, 1, 1)[phase]):
            raise ValueError("queue position mismatch")
        if phase in (1, 2) and (r5 != 1 or pr != 0x6019078 or r4 != frame[0] - 52):
            raise ValueError("wrong interrupted context")
        if phase == 2 and (field, line) != (call["field"], call["scan"]):
            raise ValueError("wrong load time")
        if phase == 4:
            if frame != (sp, ip, sr, pr, task):
                raise ValueError("changed return frame")
            result.append((gf - 1, head - 1, entry, (field, line), immediate))
            prior_frame = frame
        phase = (phase + 1) % 5
        last_tick, last_time = tick, now
    if phase or not result or start + len(result) != stop:
        raise ValueError("incomplete forced interval")
    return result


def delivery_schedule(events, samples):
    """Classify MVC1439 queue deliveries by caller, preserving same-field order.

    Supply a closed entries.tsv transaction window and its validated
    practice_delivery.deliveries result. Multiple entries in one sampled
    field do not by themselves establish a duplicate hardware interrupt.
    """
    irqs = (row for row in events if row["kind"] == "irq")
    result = []
    for sample in samples:
        row = next(irqs, None)
        if (row is None or row["field"] != sample.delivery_field
                or row["gf"] != sample.counter or row["head"] + 1 != sample.head
                or not 1 <= row["queue"] <= 4):
            raise ValueError("delivery identity mismatch")
        forced = row["r5"]
        if (forced not in (0, 1) or row["pr"] != (0x6019078 if forced else 0x60193ee)
                or bool(row["r4"]) != bool(forced) or row["r4"] % 4):
            raise ValueError("unexpected delivery caller")
        if result and (sample.counter != result[-1][0] + 1
                       or sample.delivery_field < result[-1][1]):
            raise ValueError("discontinuous delivery")
        result.append((sample.counter, sample.delivery_field, forced, row["queue"]))
    if not result or next(irqs, None) is not None:
        raise ValueError("incomplete delivery schedule")
    return result


def consumption_prefix(reference, trial):
    """Project checked fighter reads onto the trial's decoded sample counts.

    Rows are (counter, side, held, actor base, field) in execution order.
    A repeated counter on one side cannot supply two different held levels.
    Stop at the first actor mismatch or impossible demand. This is a
    diagnostic constraint, not permission to overwrite fighter state.
    """
    required = {}
    changes = {}
    observed = {}
    prior = [(-1, -1), (-1, -1)]
    if not reference or not trial:
        raise ValueError("empty read stream")
    for i, pair in enumerate(zip(reference, trial)):
        for arm, (counter, side, held, actor, field) in enumerate(pair):
            prev_count, prev_field = prior[arm]
            if (not 0 <= counter <= 65535 or counter < prev_count or field < 0
                    or field < prev_field or side not in (0, 1) or held & ~0x77f
                    or actor not in (0x3000 + 1024*side, 0x3800 + 1024*side)):
                raise ValueError("invalid fighter read")
            prior[arm] = counter, field
            if observed.setdefault((arm, counter, side), held) != held:
                raise ValueError("inconsistent decoded sample")
        old, new = pair
        if old[3] != new[3]:
            return changes, i, "actor"
        key = new[:2]
        if required.setdefault(key, old[2]) != old[2]:
            return changes, i, "conflict"
        if old[2] != new[2]:
            changes.setdefault(key, (i, new[2], old[2]))
    return changes, min(len(reference), len(trial)), "end" if len(reference) == len(trial) else "short"


def field_table(requests, applied, first=5600, stop=7600):
    """Pack a verified original MVC1653 P1 window for the MVC2284 observer.

    Require a closed, independently audited pads.bin and the corresponding
    original held1653.tsv. Fields without a new request retain their level.
    Never use the bot's uncorrected requests from a replay as the source.
    """
    requests = list(requests)
    applied = list(applied)
    if stop <= first or not requests or requests[-1][0] < first:
        raise ValueError("no requests during capture")
    if check_applied(requests, requests, applied, first, stop)["overrides"]:
        raise ValueError("reference has controller overrides")
    if any(level & 15 != 8 for _, _, level in applied):
        raise ValueError("invalid held word")
    return struct.pack(f"<{stop - first}H", *(level for _, _, level in applied))


def callback_fields(reports, polls, calls, pending, published, fighters, first, last):
    """Trace the actual report field feeding each MVC2284 input.

    Supply checked reports, polls, queue and P1 reads for ladder_history.
    A busy poll retains the last read, not the latest controller request.
    Pair by queue position and transfer order even for a repeated word.
    """
    if not 0 <= first <= last <= 65535:
        raise ValueError("invalid callback interval")
    history = ladder_history(reports, polls, calls, pending, published, fighters)
    result = {row["decoded"]: row["report"][0] for row in history
              if row["report"] and row["decoded"] is not None
              and first <= row["decoded"] <= last}
    if list(result) != list(range(first, last + 1)):
        raise ValueError("incomplete callback/queue interval")
    return result


def projection(calls, published, applied, first, last):
    """Return a candidate held field per game count, or reject this model.

    Use checked queued_publications and publications with a one-count lead,
    and a complete check_applied trace. Only P1 digital input is supported.
    """
    if not 0 < first < last <= 65535:
        raise ValueError("invalid fight window")
    levels = {}
    for field, _, held in applied:
        if (field < 0 or (levels and field != next(reversed(levels)) + 1)
                or not 0 <= held <= 65535 or held & 15 != 8):
            raise ValueError("invalid held controller level")
        levels[field] = held
    result = {}
    for count in range(first - 1, last + 1):
        if count not in calls or count not in published or calls[count]["store"] is None:
            raise ValueError(f"missing store at {count}")
        field, line, raw = calls[count]["store"]
        now = stamp(field, line)
        if published[count][1] != raw or published[count][0] < field:
            raise ValueError(f"unmatched publication at {count}")
        if count >= first:
            candidate = previous - int(previous == field and previous_line >= 232)
            if (now < previous_stamp or candidate not in levels
                    or (levels[candidate] | 0xffff0007) != raw):
                raise ValueError(f"held field projection failed at {count}")
            result[count] = candidate
        previous, previous_line, previous_stamp = field, line, now
    return result


def constraints(fields, reference, *, polls=None):
    """Group desired P1 levels by field and report impossible transitions.

    Supply candidate fields from projection and checked reference
    publications. With polls, test a Lua bot limited to pads.bin request
    fields. Without polls, test a controller that can change every field.
    Each item is (field, first count, last count, required P1 level).
    A conflict means two levels needed in one field under this model.
    """
    if not fields:
        raise ValueError("empty projection")
    if polls is not None:
        polls = list(polls)
        if not polls or polls[0] < 0 or any(a >= b for a, b in zip(polls, polls[1:])):
            raise ValueError("invalid bot polls")
    groups, conflicts = [], []
    previous = 0
    for expected, (count, field) in enumerate(fields.items(), next(iter(fields))):
        if count != expected or count not in reference or field < previous:
            raise ValueError("incomplete or unordered projection")
        previous = field
        raw = reference[count][1]
        if raw & 0xffff000f != 0xffff000f or raw > 0xffffffff or raw < 0:
            raise ValueError("expected a single digital pad")
        level = raw & 0xfff8
        if polls is not None:
            pos = bisect_right(polls, field) - 1
            if pos < 0:
                raise ValueError("no initial poll")
            field = polls[pos]
        if groups and groups[-1][0] == field:
            _, start, _, needed = groups[-1]
            if needed == level:
                groups[-1] = (field, start, count, level)
                continue
            conflicts.append((field, count - 1, count))
        groups.append((field, count, count, level))
    return groups, conflicts


def request_prefix(fields, reference, requests):
    """Return counter-triggered P1 changes up to the first impossible poll.

    Requests are (field, counter, raw P1) on the candidate. A skipped
    counter can be harmless if both required levels are identical.
    Keep the first level at a conflicting poll. Never claim the second
    level was reached. The output starts with an explicit held level.
    """
    clock = {}
    last = -1
    for field, count, _ in requests:
        if field in clock or not last < count <= 65535:
            raise ValueError("need one monotonic bot window")
        clock[field] = count
        last = count
    groups, conflicts = constraints(fields, reference, polls=clock)
    stop = conflicts[0] if conflicts else None
    changes = []
    for field, first, _, level in groups:
        if stop and first == stop[2]:
            break
        if not changes or changes[-1][1] != level:
            changes.append((clock[field], level))
    return changes, stop


def callback_prefix(fields, reference, published, applied):
    """Propose P1 edits only at measured reports before the first collision.

    Verify the old report-to-publication mapping even after the collision.
    Never assign either desired level to a conflicted field. A new capture
    must recheck the entire mapping since replay timing can move.
    """
    groups, conflicts = constraints(fields, reference)
    rows = list(applied)
    if not rows:
        raise ValueError("empty applied window")
    first = rows[0][0]
    levels = []
    for field, _, word in rows:
        if field != first + len(levels) or not 0 <= word <= 65535 or word & 15 != 8:
            raise ValueError("invalid applied window")
        levels.append(word)
    for count, field in fields.items():
        pos = field - first
        if (not 0 <= pos < len(levels) or count not in published
                or published[count][1] != (levels[pos] | 0xffff0007)):
            raise ValueError(f"publication mismatch at {count}")
    stop = conflicts[0] if conflicts else None
    edits = []
    for field, start, end, level in groups:
        if stop and field >= stop[0]:
            break
        pos = field - first
        if levels[pos] != level:
            edits.append((field, start, end, levels[pos], level))
            levels[pos] = level
    return struct.pack(f"<{len(levels)}H", *levels), edits, stop


def first_pulse(fields, reference, applied):
    """Retime one late P1 pulse on a measured callback schedule.

    Return (start, stop, level, old start, old stop), in controller fields.
    Leave commands outside the union of those two intervals untouched.
    Require a complete neutral bracket on both streams and no intermediate
    level. A single press/release cannot solve a same-field conflict.
    The proposal is diagnostic only, subject to fresh input and actor checks.
    """
    groups, conflicts = constraints(fields, reference)
    rows = list(applied)
    if not groups or not rows or rows[0][0] > groups[0][0] or rows[-1][0] < groups[-1][0]:
        raise ValueError("missing pulse levels")
    levels = {}
    for expected, (f, _, held) in enumerate(rows, rows[0][0]):
        if f != expected or not 0 <= held <= 65535 or held & 15 != 8:
            raise ValueError("invalid pulse levels")
        levels[f] = held
    neutral = 0xfff8
    for i, (start, count, _, level) in enumerate(groups):
        if level != levels[start]:
            break
    else:
        raise ValueError("no pulse difference")
    if not i or groups[i - 1][3] != neutral or levels[start] != neutral:
        raise ValueError("first difference is not a late press")
    for stop, end_count, _, after in groups[i + 1:]:
        if after != level:
            break
    else:
        raise ValueError("missing release")
    if after != neutral or any(a <= end_count for _, a, _ in conflicts):
        raise ValueError("unresolved pulse or shared callback field")
    old_start = next((f for f in range(start, stop) if levels[f] != neutral), None)
    if old_start is None or levels[old_start] != level:
        raise ValueError("no overlapping pulse")
    old_stop = next((f for f in range(old_start, groups[-1][0] + 1)
                     if levels[f] != level), None)
    if old_stop is None or old_stop <= stop or levels[old_stop] != neutral:
        raise ValueError("no late release")
    if any(w != neutral for f, _, _, w in groups if stop <= f < old_stop):
        raise ValueError("adjustment overlaps another command")
    return start, stop, level, old_start, old_stop
