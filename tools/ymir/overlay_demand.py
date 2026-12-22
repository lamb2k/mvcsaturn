"""Check MVC2078's linked MVC1439 demand trace beyond the 256-load log.

This is for a fight interval without prefetch. It refuses outstanding I/O
at either boundary. F is entry to ovl_finish, C confirms publication.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Demand:
    first: int
    finish: int
    serial: int
    group: int
    slot: int
    before: tuple
    active: tuple
    stamps: tuple

    @property
    def victim(self):
        return self.before[self.slot]


def _rows(lines):
    widths = dict(B=16, L=6, P=44, F=14, C=10)
    for line in lines:
        fields = line.split()
        if not fields or len(fields)-1 != widths.get(fields[0]):
            raise ValueError("bad row width or event")
        values = tuple(map(int, fields[1:]))
        if min(values) < 0 or max(values) > 0xffffffff:
            raise ValueError("unsigned word out of range")
        yield fields[0], values


def _boundary(rows):
    if not rows or rows[0][0] != 'B':
        raise ValueError("missing boundary")
    field, calls, count, pc, *slots = rows[0][1]
    if not pc or not 0 < count or len(rows) != 1+min(count, 256):
        raise ValueError("incomplete native log")
    native = []
    resident = [65535]*12
    for i, (event, row) in enumerate(rows[1:], 1):
        f, serial, vb, packed, victim, ticks = row
        slot, group = packed >> 16 & 32767, packed & 65535
        if (event != 'L' or f != field or i != serial or slot >= 12 or
                group >= 240 or group in resident or resident[slot] != victim):
            raise ValueError("invalid native log")
        resident[slot] = group
        native.append((vb, packed, victim, ticks))
    if count <= 256 and slots != resident:
        raise ValueError("native residents disagree")
    return field, calls, count, slots, native


def demand_history(lines, *, first=6500, stop=12400):
    """Validate one complete interval, including all twelve physical slots."""
    rows = list(_rows(lines))
    bounds = [i for i, (e, _) in enumerate(rows) if e == 'B']
    if len(bounds) != 2 or bounds[0] or first >= stop:
        raise ValueError("missing or extra boundary")
    _, end = bounds
    begin = next((i for i, (e, _) in enumerate(rows) if e not in ('B','L')), end)
    lo, serial, count, resident, old = _boundary(rows[:begin])
    hi, calls_end, loads_end, final, native = _boundary(rows[end:])
    if (lo != first or hi != stop or count > 256 or native[:count] != old):
        raise ValueError("wrong interval or changed native prefix")
    last, pick, done = first, None, False
    calls, demands = [], []
    for event, row in rows[begin:end]:
        if event not in ('C','P','F'):
            raise ValueError("unexpected boundary data")
        f, game, index, n, group, slot, op, delay = row[:8]
        if (not last <= f < stop or index != serial or n != count or
                game > 65535 or slot >= 12 or group >= 240 or delay or
                op != {'C':0x63a2, 'P':0x968c, 'F':0x2f86}[event]):
            raise ValueError("incorrect order, counter or probe")
        last = f
        if event == 'P':
            if (pick or group in resident or tuple(resident) != row[8::3]
                    or row[9+slot*3] or max(row[9::3]) >= 1<<18):
                raise ValueError("invalid or active victim")
            pick = row
        elif event == 'F':
            if (not pick or done or pick[2:6] != row[2:6] or
                    row[8] != resident[slot] or row[9] > 65535 or
                    row[10:] != (0, 2, 1, 0x6016a6e)):
                raise ValueError("failed, unexpected or crossed transfer")
            if count < 256 and (count >= len(native) or
                    native[count][1:] != (slot << 16 | group, *row[8:10])):
                raise ValueError("finish disagrees with native load log")
            resident[slot] = group
            count += 1
            done = True
            demands.append(Demand(pick[0], f, serial, group, slot,
                                  pick[8::3], pick[9::3], pick[10::3]))
        else:
            if (resident[slot] != group or row[9] != group or row[8] & 1 or
                    (pick and (not done or row[4:6] != pick[4:6]))):
                raise ValueError("unpublished or incorrect destination")
            calls.append(row[:6])
            serial += 1
            pick, done = None, False
    if (not calls or pick or serial != calls_end or count != loads_end or
            resident != final):
        raise ValueError("incomplete interval or wrong final slots")
    return calls, demands


@dataclass(frozen=True)
class OpeningLoad:
    first: int
    finish: int
    group: int
    slot: int
    victim: int
    active: tuple


def opening_loads(rows, slots, groups):
    """Check one continuous MVC2175 window on the fixed 12-slot link.

    Caller verifies the ELF and joins fills and interrupts independently.
    A search from mvc_ovl_tick is not a transfer. These windows have no
    asynchronous overlay publication. Reject that case, including pending
    requests on either boundary. Ignore RAM page pointers for code residency.
    """
    if not rows or len(slots) != 12 or len(groups) != 240:
        raise ValueError("incomplete fixed layout or trace")
    pick, resident, last = None, None, 0
    loads = []
    sites = {0x60145b8: 0x2f86, 0x6015890: 0x2f86, 0x6015c14: 0x2f86,
             0x60a2410: 0xd240, 0x604607c: 0x2f86, 0x60190b0: 0x2f86,
             0x60632f0: 0x52ef, 0x606330c: 0x51ee, 0x6063450: 0x714e}
    for row in rows:
        if (len(row) != 68 or any(type(v) is not int or not 0 <= v <= 0xffffffff
                                  for v in row)):
            raise ValueError("invalid slot sample")
        f, pc, op, delay, pr, group, slot, victim = row[:8]
        pending, request, transfer, dst, ok = row[13:18]
        before, active = row[20:56:3], row[21:56:3]
        if (not f or f < last or delay or sites.get(pc) != op or pending != 65535
                or max(active) > 18*255):
            raise ValueError("unexpected probe or pending overlay")
        last = f
        if resident is None:
            resident = list(before)
        used = set()
        for i, g in enumerate(before):
            if g == 65535:
                if active[i]:
                    raise ValueError("active empty slot")
                continue
            if g >= len(groups) or g in used:
                raise ValueError("unknown or duplicate group")
            used.add(g)
            size, _, kind = slots[i]
            if groups[g]['kind'] != kind or groups[g]['need'] > size:
                raise ValueError("ineligible resident")
        if pick is not None:
            if (pc != 0x6015890 or pr != 0x6016a6e or slot >= 12
                    or group != pick[5] or victim != resident[slot]
                    or active[slot] or pick[21+3*slot] or row[8] > 65535
                    or (request, transfer, dst, ok) != (2, group, slots[slot][1], 1)):
                raise ValueError("unmatched transfer or active eviction")
            resident[slot] = 65535
            if (list(before) != resident or active != pick[21:56:3]
                    or row[22:56:3] != pick[22:56:3]):
                raise ValueError("unexpected slot change during transfer")
            loads.append(OpeningLoad(pick[0], f, group, slot, victim, tuple(active)))
            resident[slot] = group
            pick = None
            continue
        if list(before) != resident or pc == 0x6015890:
            raise ValueError("unexplained residency change")
        if pc == 0x60145b8:
            if (request or group >= len(groups) or group in used or
                    pr not in (0x6016992, 0x6016d66)):
                raise ValueError("unexpected slot search")
            if pr == 0x6016992:
                pick = row
    if pick or not loads or rows[-1][1] == 0x6015890:
        raise ValueError("missing completion or publication")
    return tuple(loads)


def idle_until_replacement(rows, group, replacement):
    """Check one proposed earlier retirement against opening_loads samples.

    Start at the proposed decision. End at the last sample of the fight
    window, including the observed finish and its publication. Activity
    snapshots and stamps cannot certify the absence of sleeping pointers.
    """
    if (not rows or any(len(r) != 68 for r in rows) or
            not 0 <= group < 240 or replacement.victim != group or
            not 0 <= replacement.slot < 12 or rows[0][0] > replacement.first):
        raise ValueError("missing retirement window")
    slot = replacement.slot
    ends = [i for i, r in enumerate(rows)
            if r[0] == replacement.finish and r[1] == 0x6015890
            and tuple(r[5:8]) == (replacement.group, slot, group)]
    if len(ends) != 1 or not 0 < ends[0] < len(rows)-1:
        raise ValueError("missing or ambiguous replacement")
    end = ends[0]
    at = 20 + 3*slot
    stamp = rows[0][at+2]
    if (rows[end-1][0] != replacement.first or rows[end-1][1] != 0x60145b8
            or rows[end-1][4] != 0x6016992 or rows[end-1][5] != replacement.group
            or rows[end+1][at] != replacement.group):
        raise ValueError("replacement was not published")
    for i, row in enumerate(rows[:end+1]):
        if (row[at] != (65535 if i == end else group) or row[at+1]
                or row[at+2] != stamp):
            raise ValueError("resident moved, active or touched")
    if any(group in r[20:56:3] or (r[1] == 0x6015890 and r[5] == group)
           for r in rows[end+1:]):
        raise ValueError("retired group returned")
    return end


def dispatch_window(rows, loads, *, picks, packed):
    """Join MVC2214 dispatches to independently checked opening_loads.

    Begin before a dispatch or slot choice. Cover all transfers through
    the final publication and check the four low slots after every use.
    The packed selection is authoritative only at a touch pass.
    """
    sites = {0x60167e4: 0x63a2, 0x6016992: 0x968c, 0x6015890: 0x2f86,
             0x6016e36: 0x07d6}
    if (not rows or not loads or not picks or any(not 0 <= g < 240 for g in picks)
            or any(len(load.active) != 12 for load in loads)):
        raise ValueError("missing dispatch interval")
    pending, finished, touches = None, False, []
    index = last = 0
    calls = count = clock = None
    for row in rows:
        if len(row) != 32 or any(type(v) is not int or not 0 <= v <= 0xffffffff for v in row):
            raise ValueError("invalid dispatch sample")
        f, pc, op, delay, serial, n, now, team, r7, r13, r0, group, slot, victim = row[:14]
        before, active, stamps = row[20::3], row[21::3], row[22::3]
        if calls is None:
            calls, count, clock = serial, n, now
            resident, used = list(before), list(stamps)
        if (not f or f < last or delay or sites.get(pc) != op or slot >= 12
                or calls != serial or count != n or now != (base if touches else clock)
                or list(before) != resident or list(stamps) != used
                or max(active) >= 1 << 18 or max(used) > clock
                or (slot < 4 and row[19] != resident[slot])):
            raise ValueError("incorrect dispatch, resident, stamp or counter")
        last = f
        live = [g for g in resident if g != 65535]
        if (len(set(live)) != len(live) or any(g >= 240 for g in live)
                or any(g == 65535 and mask for g, mask in zip(resident, active))):
            raise ValueError("bad resident set")
        if pc == 0x6016e36:
            if not touches:
                base = clock
                touches = [resident.index(g) for g in picks if g in resident]
            clock += 1
            if (pending or team != packed or not touches or touches[0] != slot
                    or (r0, r7, r13) != (0x60e7b70, slot*4, clock)):
                raise ValueError("incorrect fighter touch")
            touches.pop(0)
            used[slot] = clock
            continue
        if touches or group >= 240:
            raise ValueError("partial touch or unknown group")
        if pc == 0x6016992:
            if pending or index >= len(loads) or group in live or r0 != slot:
                raise ValueError("unexpected slot choice")
            pending = loads[index]
            expected = (pending.first, pending.group, pending.slot, pending.victim)
            if ((f, group, slot, row[19]) != expected or pending.active[slot]
                    or tuple(map(bool, active)) != tuple(map(bool, pending.active[:4]))):
                raise ValueError("choice differs from load history")
            if slot < 4:
                resident[slot] = 65535
            continue
        if pc == 0x6015890:
            if (not pending or finished or row[19] != 65535
                    or (f, group, slot, victim) != (pending.finish, pending.group,
                                                   pending.slot, pending.victim)):
                raise ValueError("wrong transfer")
            count += 1
            finished = True
            if slot < 4:
                resident[slot] = group
        else:
            if (r13 & 1 or group != row[19] or (pending and
                    (not finished or (group, slot) != (pending.group, pending.slot)))):
                raise ValueError("wrong call target")
            if pending:
                index += 1
                pending, finished = None, False
            calls += 1
        clock += 1
        if slot < 4:
            used[slot] = clock
    if pending or touches or index != len(loads):
        raise ValueError("incomplete transfer history")
    return tuple(resident), tuple(used), clock


def selection_comparison(control, trial):
    """Verify the one changed choice in two checked dispatch windows.

    Both start at the same dispatch. Require identical execution through
    the return from ovl_pick1, except R0, the slot and the evicted group.
    Subsequent loads and deliveries must be assessed independently.
    """
    def prefix(rows):
        if not rows or any(len(r) != 32 for r in rows):
            raise ValueError("missing selection history")
        found = [i for i, r in enumerate(rows) if r[1] == 0x6016992 and r[11] == 21]
        if len(found) != 1:
            raise ValueError("missing or repeated selection")
        return rows[:found[0]+1]

    a, b = prefix(control), prefix(trial)
    slot = idle_selection_slot(a)
    if (a[:-1] != b[:-1] or a[-1][10] != a[-1][12]
            or a[-1][19] != a[-1][20+3*a[-1][12]]):
        raise ValueError("unmatched selection history")
    expected = list(a[-1])
    expected[10] = expected[12] = slot
    expected[19] = 20
    if tuple(expected) != b[-1]:
        raise ValueError("wrong selection change")
    return a[-1][0], a[-1][4], 21, a[-1][12], slot


def idle_selection_slot(rows):
    """Find the retired group 20 on the checked Stage 3 return only.

    Supply the dispatch_window prefix ending at the group 21 request.
    Require a call, active samples, then observed retirement before the
    request. Do not infer inactivity from the final sample alone.
    """
    if not rows or any(len(r) != 32 for r in rows):
        raise ValueError("missing selection prefix")
    request = rows[-1]
    if (request[1] != 0x6016992 or request[11] != 21 or request[12] >= 4
            or request[15:19] != (4, 2, 2, 0) or request[7] != 0xffffffff
            or request[19] not in (4, 6) or request[20::3].count(20) != 1):
        raise ValueError("wrong selection request")
    slot = request[20::3].index(20)
    if slot == request[12]:
        raise ValueError("choice already uses title slot")
    starts = [i for i, r in enumerate(rows) if r[1] == 0x60167e4 and r[11] == 20]
    if len(starts) != 1:
        raise ValueError("ambiguous title use")
    first = starts[0]
    call = rows[first]
    at = 20 + slot*3
    if (call[12] != slot or call[at] != 20 or call[at+1]
            or call[15:19] != (4, 2, 0, 0)):
        raise ValueError("wrong title call")
    seen = retired = False
    for r in rows[first+1:]:
        if r[at] != 20 or r[at+2] != call[6]+1 or r[15:17] != (4, 2):
            raise ValueError("title changed or touched")
        if r[at+1]:
            if retired or r[at+1] != 1:
                raise ValueError("title active again or in another context")
            seen = True
        elif seen:
            retired = True
    if not retired or request[at+1]:
        raise ValueError("no observed retirement")
    return slot
