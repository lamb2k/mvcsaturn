"""Audit passive MVC937 fixed-slot observations from boot to the end of play.

Only the two checked SH-2 layouts are supported. Site and instruction pairs
come from disassembly of the matched links. Do not infer residency from the
sampled field counters alone. Slot numbers change independently of groups.
"""
from dataclasses import dataclass


EMPTY = 65535
CONTEXTS = 18


@dataclass(frozen=True)
class Transfer:
    start: int
    finish: int
    game: int
    group: int
    slot: int
    victim: int


def layout_rows(lines, split):
    slots = [tuple(map(int, line.split())) for line in lines]
    expected = [(0, 0x22c1e0, 53248), (0, 0x2391e0, 43792),
                (0, 0x243cf0, 42992), (0, 0x24e8e0, 40544)]
    base = 0x2787000
    for kib in ([16]*3 + [10] + [16]*4 + [6] if split else [16]*8):
        expected.append((1, base, kib*1024))
        base += kib*1024
    if len(slots) != len(expected) or any(
            len(row) != 6 or row[:4] != (i, *expected[i])
            for i, row in enumerate(slots)):
        raise ValueError("wrong slot map for this observer")
    return slots


def verify(layout, table, events, *, split, active_field):
    """Cross-check selection, publication, stack snapshots and entry addresses."""
    slots = layout_rows(layout, split)
    count = len(slots)
    groups = [tuple(map(int, line.split())) for line in table]
    if (len(groups) != 304 or
            any(len(row) != 3 or row[0] != i or row[1] not in (0, 1, 2)
                or row[2] <= 0 for i, row in enumerate(groups[:240])) or
            any(len(row) != 2 or row[0] != i or not (0 <= row[1] < 240 or row[1] == EMPTY)
                for i, row in enumerate(groups[240:]))):
        raise ValueError("bad group table")
    shift = 4 if split else 0
    pick, ask = 0x60169c2 + shift, 0x6016d96 + shift
    touch, refresh = 0x6016822 + shift, 0x6016e66 + shift
    finish, call = 0x60158b8, 0x6014348
    choice_size = 7 + count*(2+CONTEXTS) + CONTEXTS
    sites = {pick: (0x968c, choice_size), ask: (0x6103, choice_size),
             finish: (0x2f86, 8), call: (0x4f22, 8),
             touch: (0x636, 3), refresh: (0x7d6, 3)}
    resident, age = [EMPTY]*count, [0]*count
    pending = None
    loads, calls = [], []
    clock = touches = max_live = max_depth = 0
    previous = -1
    checked = False
    for line in events:
        field, game, pc, op, *args = map(int, line.split())
        if field < previous or not 0 <= game <= 65535 or sites.get(pc) != (op, len(args)):
            raise ValueError(f"invalid site, width or timestamp at field {field}")
        previous = field
        if not checked and field >= active_field:
            if [(s[4], s[5]) for s in slots] != list(zip(resident, age)):
                raise ValueError("active field snapshot mismatch")
            checked = True
        if pc in (pick, ask):
            group, selected, stamp, *fighters = args[:7]
            if not 0 <= group < 240 or group in resident or stamp != clock:
                raise ValueError("invalid missing group or clock")
            active = set()
            depth = [0]*CONTEXTS
            for j in range(count):
                start = 7+j*(CONTEXTS+2)
                current, used, *refs = args[start:start+CONTEXTS+2]
                if (current != resident[j] or used != age[j] or
                        any(n < 0 for n in refs) or (current == EMPTY and any(refs))):
                    raise ValueError("stale residency, age or live reference")
                if any(refs):
                    active.add(j)
                for k, n in enumerate(refs):
                    depth[k] += n
            if depth != args[-CONTEXTS:] or max(depth) > 12:
                raise ValueError("active stack depth mismatch")
            pins = {groups[240+side+fighter//2][1] for fighter in fighters
                    if 2 <= fighter < 64 and not fighter % 2 for side in (0, 32)}
            _, kind, need = groups[group]
            eligible = [((0, cap) if resident[j] == EMPTY else
                         (1, resident[j] in pins, age[j]), j)
                        for j, k, _, cap, _, _ in slots
                        if j not in active and kind in (k, 2) and need <= cap]
            if not eligible or min(eligible)[1] != selected:
                raise ValueError(f"unexpected victim at field {field}")
            if pc == pick:
                if pending is not None:
                    raise ValueError("overlapping demand")
                pending = (field, group, selected, resident[selected])
            elif resident[selected] == EMPTY:
                raise ValueError("untracked prefetch")
        elif pc == finish:
            group, j, victim, caller, stamp, dest, cap, ok = args
            if (not 0 <= j < count or not 0 <= group < 240 or
                    resident[j] != victim or stamp != clock or ok != 1 or
                    (dest, cap) != slots[j][2:4] or cap < groups[group][2]
                    or groups[group][1] not in (slots[j][1], 2)):
                raise ValueError("transfer destination, group or clock mismatch")
            if pending is None:
                if ((group, j) not in ((21, 2), (69, 11)) or victim != EMPTY or
                        resident[3] != 20 or resident[10] != 27 or
                        (group == 69 and resident[2] != 21) or caller != 0x6016f1c + shift):
                    raise ValueError("unrecognized title transfer")
                start = field  # Only completion is observed for title preloads.
            else:
                if pending[1:] != (group, j, victim) or caller != 0x6016a9e + shift:
                    raise ValueError("demand completion mismatch")
                start = pending[0]
                pending = None
            loads.append(Transfer(start, field, game, group, j, victim))
            resident[j] = group
            clock += 1
            age[j] = clock
        elif pc in (touch, refresh):
            j, group, stamp = args
            if not 0 <= j < count or resident[j] != group or group == EMPTY or stamp != clock+1:
                raise ValueError("invalid touch")
            clock = age[j] = stamp
            touches += pc == touch
        else:
            mask, total, depth, address = args[:4]
            hits = [j for j, _, base, cap, _, _ in slots if base <= address < base+cap]
            if (len(hits) != 1 or not 0 < mask < 1 << count or
                    not 0 < depth <= 12 or total < max(depth, mask.bit_count()) or
                    any(mask & (1 << j) and group == EMPTY for j, group in enumerate(resident))):
                raise ValueError("invalid call or live mask")
            j = hits[0]
            offset = address-slots[j][2]
            if not mask & (1 << j) or offset >= groups[resident[j]][2]:
                raise ValueError("call outside active code")
            max_live = max(max_live, (mask >> 4).bit_count())
            max_depth = max(max_depth, depth)
            calls.append((field, game, j, resident[j], offset))
    if not checked or not calls or len(calls) != touches or pending is not None:
        raise ValueError("incomplete trace")
    return loads, calls, max_live, max_depth
