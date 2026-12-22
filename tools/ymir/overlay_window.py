"""Review sampled overlay residency around a paired fight capture.

Sampling cannot establish stack safety between fields. The loader must
check live references, command ownership and cache state when issuing.
"""
from itertools import pairwise


def window(lines, timed, *, lo, hi, slot, old, target):
    if not 0 <= slot < 12 or old == target or lo >= hi or not 0 <= target < 65535:
        raise ValueError("invalid overlay window")
    rows = [list(map(int, line.split())) for line in lines]
    rows = [r for r in rows if lo <= r[0] <= hi]
    if any(len(r) != 47 for r in rows) or [r[0] for r in rows] != list(range(lo, hi+1)):
        raise ValueError("invalid slot samples")
    if any(r[2] != 8 or r[10] for r in rows):
        raise ValueError("outside fight or loader failure")
    # The request ID can stay constant across back-to-back reads. Check
    # every resident slot, including short-lived copies before eviction.
    for r in rows:
        if r[11::3].count(target) > 1:
            raise ValueError(f"duplicate group {target} at field {r[0]}")
    j = 11+3*slot
    if rows[0][j] != old or rows[-1][j] != target:
        raise ValueError("wrong resident endpoints")
    history = [rows[0][j]]
    for a, b in pairwise(rows):
        if a[j] != b[j]:
            history.append(b[j])
            if a[j+1]:
                raise ValueError("last sample still active")
        if b[j] == 65535 and b[j+1]:
            raise ValueError("empty slot has references")
    if history != [old, 65535, target]:
        raise ValueError("missing or repeated replacement")
    pending = [r for r in rows if r[j] == 65535]
    if any(r[6] != target or r[5] not in (1, 2) for r in pending):
        raise ValueError("unexpected request")
    done = next(r for r in rows if r[j] == target)
    touch = next((r[0] for r in rows if r[j] == target and r[j+2] != done[j+2]), None)
    if any(int(timed[r[0]]['gf']) != r[1] for r in rows):
        raise ValueError("field alignment")
    def changes(key):
        return [lo]+[f for f in range(lo+1,hi+1) if timed[f][key] != timed[f-1][key]]
    pixels = changes("pixels")
    return dict(first_pending=pending[0][0], resident=done[0], next_stamp=touch,
                pending_fields=len(pending), changed=len(pixels)-1,
                worst=max(b-a for a,b in pairwise(pixels+[hi])),
                pictures=int(timed[hi]["pic"])-int(timed[lo]["pic"]),
                ticks=int(timed[hi]["tick"])-int(timed[lo]["tick"]))


def replacement(lines, timed, *, slot, old, target, start):
    """Audit the first replacement after start in a 12-slot field trace.

    Require an observed pending request to the expected group. A quiet
    sample cannot substitute for a live reference check at issue time.
    """
    if not 0 <= slot < 12 or old == target or not all(0 <= k < 65535 for k in (old, target)):
        raise ValueError("invalid replacement")
    pending = done = touch = previous = stamp = last = None
    for line in lines:
        field, gf, _, req, *cells = line.split()
        f = int(field)
        if f < start:
            continue
        if f != (start if previous is None else previous+1) or len(cells) != 12:
            raise ValueError("missing slot sample")
        previous = f
        values = [tuple(map(int, c.split(":"))) for c in cells]
        if any(len(c) != 3 or c[0] == 65535 and c[2] for c in values):
            raise ValueError("invalid slot state")
        if sum(c[0] == target for c in values) > 1:
            raise ValueError("duplicate target")
        if f not in timed or int(timed[f]["gf"]) != int(gf) or int(timed[f]["req"]) != int(req):
            raise ValueError("unaligned timing")
        group, used, active = values[slot]
        if f == start and group != old:
            raise ValueError("unexpected original group")
        if done is not None:
            if group != target:
                break
            if touch is None and (used != stamp or active):
                touch = f
        elif group == old and pending is None:
            if stamp != used or active:
                last = f
        elif group == 65535:
            if int(req) not in (1, 2) or int(timed[f]["rom"]) != target:
                raise ValueError("wrong pending transfer")
            if pending is None:
                pending = f
        elif group == target and pending is not None:
            done = f
            if active:
                touch = f
        else:
            raise ValueError("unexpected replacement")
        stamp = used
    if done is None:
        raise ValueError("no observed publication")
    return dict(last_observed=last, pending=pending, resident=done,
                wait_samples=done-pending, touch=touch)


def demand_choices(lines):
    """Parse MVC734 demand decisions before the runtime invalidates a slot.

    Each slot records resident group, last use and total live references.
    Only the diagnostic's alternative slot has a pin check in this trace.
    """
    choices = []
    for line in lines:
        parts = line.split()
        if len(parts) != 22:
            raise ValueError("invalid demand row")
        field, gf, group, default = map(int, parts[:4])
        slots = [tuple(map(int, cell.split(":"))) for cell in parts[4:16]]
        pinned, chosen = map(int, parts[-2:])
        if (field < 0 or not 0 <= gf <= 65535 or not 0 <= group < 65535
                or not 0 <= default < 12 or not 0 <= chosen < 12
                or pinned not in (0, 1) or any(len(s) != 3 or min(s) < 0
                    or s[0] > 65535 or (s[0] == 65535 and s[2]) for s in slots)
                or (choices and field < choices[-1]["field"])):
            raise ValueError("invalid demand state")
        if slots[chosen][2] or slots[default][2] or any(s[0] == group for s in slots):
            raise ValueError("live victim or redundant load")
        if default != chosen and (chosen != 9 or slots[9][0] != 227 or pinned):
            raise ValueError("unverified alternative")
        choices.append(dict(field=field, gf=gf, group=group, default=default,
                            chosen=chosen, slots=slots, evicted=slots[chosen][0]))
    if not choices:
        raise ValueError("empty demand trace")
    return choices


def repeat_demands(choices):
    """Return observed reuse after eviction. Prefetches can hide other reuse."""
    evicted = {}
    result = []
    for row in choices:
        group = row["group"]
        if group in evicted:
            old = evicted.pop(group)
            result.append((group, old["group"], old["field"], row["field"]))
        if row["evicted"] != 65535:
            evicted[row["evicted"]] = row
    return result


def _trace_rows(lines, width):
    rows = [tuple(map(int, line.split())) for line in lines]
    if not rows or any(len(r) != width or min(r) < 0 for r in rows):
        raise ValueError("bad trace row")
    if any(a[0] > b[0] for a, b in pairwise(rows)):
        raise ValueError("unordered trace")
    return rows


def _load_history(events):
    """Replay the complete, bounded Classic load log from empty slots."""
    history = [(65535,)*12]
    for _, serial, _, packed, victim, _ in events:
        slot, group = (packed >> 16) & 0x7fff, packed & 0xffff
        slots = list(history[-1])
        if (serial != len(history) or serial > 256 or
                slot >= 12 or packed > 0xffffffff or group >= 240 or
                victim != slots[slot] or group in slots):
            raise ValueError("invalid load order")
        slots[slot] = group
        history.append(tuple(slots))
    return history


def intro_tail(admissions, completions, samples):
    """Audit the first Classic T20.0 opportunity in the MVC1663 observer.

    The entry probe runs inside a field. The slot probe reads before each
    field, so check that field's successor against the completion log.
    This is a retrospective test, never a runtime eviction policy.
    """
    empty = 65535

    calls = _trace_rows(admissions, 28)
    events = _trace_rows(completions, 6)
    frames = _trace_rows(samples, 48)
    if any(a[0]+1 != b[0] for a, b in pairwise(frames)):
        raise ValueError("field gap")
    if any(r[9] or r[7] != r[10]+r[11] for r in frames):
        raise ValueError("loader counters")
    if len(events) != frames[-1][7]:
        raise ValueError("incomplete load log")
    history = _load_history(events)
    count = 0
    by_field = {}
    for r in frames:
        field = r[0]
        while count < len(events) and events[count][0] <= field:
            count += 1
        if count != r[7] or any(g != empty and g != history[count][i]
                                for i, g in enumerate(r[12::3])):
            raise ValueError("load and field disagree")
        by_field[field] = r

    # Check the first candidate after the intro's demand for group 28.
    # A later idle call must not hide contention on the first one.
    for a in calls:
        if (a[2:7] == (0x6016d74, 8, 19, 3, 0x12201408) and
                a[15] == 0x99 and a[16::3] == (12, 4, 6, 20)):
            if not 0 < a[14] <= len(events):
                raise ValueError("invalid completion index")
            last = events[a[14]-1]
            if last[3] == (10 << 16 | 28):
                break
    else:
        raise ValueError("no matching intro")
    start, stamp = a[0], a[27]
    if (a[7:14] != (empty, 0, empty, 0, 0, 0, 0) or a[26] or
            start not in by_field or start+1 not in by_field or
            not by_field[start][7] <= a[14] <= by_field[start+1][7]):
        raise ValueError("busy or unaligned admission")
    if by_field[start+1][42] != 28 or by_field[start+1][7] != a[14]:
        raise ValueError("intro not resident or another immediate load")
    end = next((e for e in events[a[14]:] if (e[3] >> 16 & 0x7fff) == 3
                or e[3] & 0xffff in (19, 20, 161)), None)
    if not end or end[3:5] != (3 << 16 | 161, 20):
        raise ValueError("competing or absent demand")
    finish = end[0]
    if finish <= start+1 or finish not in by_field:
        raise ValueError("no demand interval")
    pending = None
    quiet = 0
    for field in range(start+1, finish):
        r = by_field[field]
        if (r[2] != a[6] or r[22] or r[23] != stamp or
                161 in r[12::3] or r[12:21:3] != (12, 4, 6)):
            raise ValueError("slot reuse or changed team")
        if r[21] == empty:
            if r[3:7] != (empty, 1, 161, 0x24e8e0):
                raise ValueError("wrong transfer")
            if pending is None:
                pending = field
        elif r[21] != 20 or pending is not None:
            raise ValueError("unexpected occupant")
        elif field == start+1+quiet and r[3:5] == (empty, 0) and r[7] == a[14]:
            quiet += 1
    if pending is None or by_field[finish][21] != 161:
        raise ValueError("missing demand or publication")
    if quiet < finish-pending:
        raise ValueError("initial quiet span shorter than observed demand")
    return dict(admit=start, game=a[1], quiet_samples=quiet,
                demand=pending, resident=finish, pending_samples=finish-pending)


def dispatch_history(counters, calls, picks, completions):
    """Check MVC1666's bounded trace of fixed Classic overlay calls.

    Calls are sampled before sat_ovl.calls increments. A field edge can
    fall between the probe and increment. Require exact serial coverage
    from the first to the last field and check each call against the load
    log at that serial, including multiple transfers in the same field.
    """
    bounds = _trace_rows(counters, 3)
    entries = _trace_rows(calls, 6)
    decisions = _trace_rows(picks, 18)
    events = _trace_rows(completions, 6)
    first, base, _ = bounds[0]
    last, stop, _ = bounds[-1]
    if (last <= first or len(bounds) != last-first+1 or
            any(r[0] != first+i for i, r in enumerate(bounds)) or
            len(entries) != stop-base):
        raise ValueError("incomplete dispatch interval")
    history = _load_history(events)
    offset = 0
    loaded = 0
    for f, total, _ in bounds:
        if total < base or total-base not in (offset, offset-1) or (
                total-base == offset-1 and entries[offset-1][0] != f-1):
            raise ValueError("field counter drift")
        while offset < len(entries) and entries[offset][0] == f:
            _, game, serial, n, group, slot = entries[offset]
            if (f == last or serial != base+offset or game > 65535 or
                    not loaded <= n < len(history) or slot >= 12 or group >= 240 or
                    history[n][slot] != group or (n and events[n-1][0] > f+1) or
                    (n < len(events) and events[n][0] <= f)):
                raise ValueError("invalid resolved call")
            loaded = n
            offset += 1
    if offset != len(entries):
        raise ValueError("unordered calls")
    previous = -1
    for f, game, serial, n, group, slot, *cells in decisions:
        if (not first <= f < last or not base <= serial < stop or
                (serial > base and entries[serial-base-1][0] > f) or
                not previous < n < len(events) or slot >= 12 or game > 65535 or
                tuple(cells[::3]) != history[n][:4] or
                (slot < 4 and cells[3*slot+1]) or
                events[n][3] != (slot << 16 | group) or events[n][0] <= f):
            raise ValueError("invalid demand decision")
        call = entries[serial-base]
        if call[0] < f or call[3:] != (n+1, group, slot):
            raise ValueError("demand call mismatch")
        previous = n
    if [r[3] for r in decisions] != [i for i, e in enumerate(events)
                                      if first < e[0] <= last and not e[3] >> 31]:
        raise ValueError("missing demand decisions")
    return entries, decisions


def pool_window(raw, pages, pointer, *, first, last, lo, hi, reserved):
    """Check a complete MVC1673 capture and intersect sampled free pages.

    first..last is the capture, lo..hi the review interval, both inclusive.
    Page numbers and exclusions come from the exact linked image. A page
    could still have been claimed and returned between samples.
    """
    from struct import Struct
    sample = Struct("<III704s")
    if (not 0 <= first <= lo <= hi <= last or
            len(raw) != (last-first+1)*sample.size):
        raise ValueError("invalid capture interval")
    count = len(pages)
    if (not 1 <= count <= 704 or not 0x2400000 <= pointer <= 0x2800000-2*count
            or pointer % 2 or any(type(p) is not int or not 0 <= p < 1024 for p in pages)
            or len(set(pages)) != count):
        raise ValueError("invalid page directory")
    start = pointer-0x2400000
    directory = range(start//4096, (start+2*count-1)//4096+1)
    if set(pages).intersection(reserved) or set(pages).intersection(directory):
        raise ValueError("reserved page")
    claimed = bytearray(count)
    minimum = count
    for index, (field, n, ptr, owners) in enumerate(sample.iter_unpack(raw)):
        if (field != first+index or n != count or ptr != pointer or any(owners[n:])):
            raise ValueError("invalid ownership sample")
        if lo <= field <= hi:
            minimum = min(minimum, owners.count(0, 0, n))
            for i, owner in enumerate(owners[:n]):
                claimed[i] |= owner
    free = [p for p, used in zip(pages, claimed) if not used]
    runs = []
    for p in free:
        if runs and p == runs[-1][1]+1:
            runs[-1] = runs[-1][0], p
        else:
            runs.append((p, p))
    return dict(minimum=minimum, common=len(free), runs=runs)
