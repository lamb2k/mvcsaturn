"""Screen MVC735 overlay evictions against later observed calls.

Uses future knowledge only to bound opportunities on the recorded path.
No change to the runtime. An alternative can change later placements,
timing and game state. Never add the local opportunities as savings.
"""
from bisect import bisect_right
from collections import defaultdict
from overlay_window import demand_choices

EMPTY = 65535


def verify_redirect(control, trial, evidence, groups, layout):
    """Check one MVC884 substitution against the observed decision and layout.

    The original victim log's pin flag describes a different probe. Require
    the separate live-reference and pin observations for this replacement.
    This validates the decision only. Check subsequent loads independently.
    """
    base, changed = list(control), list(trial)
    proof = [tuple(map(int, line.split())) for line in evidence]
    if len(proof) != 1 or len(proof[0]) != 8:
        raise ValueError("expected one redirect")
    f, gf, group, default, live, pinned, old, kept = proof[0]
    if live or pinned or (group, default, old, kept) != (234, 10, 232, 213):
        raise ValueError("unexpected redirect")
    picks = demand_choices(base)
    indices = [i for i, p in enumerate(picks)
               if (p["field"], p["gf"], p["group"], p["default"]) == (f, gf, group, default)]
    if len(indices) != 1:
        raise ValueError("missing control decision")
    i = indices[0]
    if len(changed) <= i or changed[:i] != base[:i]:
        raise ValueError("earlier victim mismatch")
    passive = base[i].split()
    if (passive[-1] != str(default) or changed[i].split() != passive[:-1] + ["8"]
            or picks[i]["evicted"] != kept or picks[i]["slots"][8][::2] != (old, 0)):
        raise ValueError("wrong slot or live replacement")
    # The shared parser also accepts the older slot-nine experiment.
    # This pair permits only the single proven slot-eight substitution.
    normalized = demand_choices([*base[:i+1], *changed[i+1:]])
    if any(p["chosen"] != p["default"] for rows in (picks, normalized) for p in rows):
        raise ValueError("additional redirect")
    table = [tuple(map(int, row.split())) for row in groups]
    slots = [tuple(map(int, row.split())) for row in layout]
    if (len(slots) != 12 or len(table) != 304 or table[group] != (group, 1, 15664)
            or slots[8][:4] != (8, 1, 0x2797000, 16384)
            or slots[10][:4] != (10, 1, 0x279f000, 16384)):
        raise ValueError("wrong slot geometry")
    for fighter in map(int, passive[16:20]):
        if not 2 <= fighter < 64 or fighter % 2:
            raise ValueError("unexpected fighter")
        for index in (fighter//2, 32+fighter//2):
            row = table[240+index]
            if len(row) != 2 or row[0] != index or row[1] == old:
                raise ValueError("invalid or protected replacement")
    return f, gf


def screen(layout, groups, victims, calls):
    slots = [tuple(map(int, line.split())) for line in layout]
    table = [tuple(map(int, line.split())) for line in groups]
    if ([s[0] for s in slots] != list(range(12)) or any(len(s) != 6 or
            s[1] not in (0, 1) or s[3] < 1 for s in slots)):
        raise ValueError("bad slot layout")
    entries, players = table[:-64], table[-64:]
    if (not entries or [t[0] for t in entries] != list(range(len(entries)))
            or any(len(t) != 3 or t[1] not in (0, 1, 2) or t[2] < 0 for t in entries)
            or [p[0] for p in players] != list(range(64)) or any(len(p) != 2 for p in players)):
        raise ValueError("bad group table")
    raw = list(victims)
    picks = demand_choices(raw) if raw else []
    uses = defaultdict(list)
    last = -1
    for line in calls:
        f, gf, j, group, offset = map(int, line.split())
        if (f < last or not 0 <= j < 12 or not 0 <= group < len(entries)
                or not 0 <= offset < slots[j][3] or not 0 <= gf <= 65535):
            raise ValueError("invalid overlay call")
        uses[group].append(f)
        last = f
    if not uses:
        raise ValueError("missing calls")
    # Last request may still be loading at capture end, before callit.
    for decision in picks:
        uses[decision["group"]].append(decision["field"])
        last = max(last, decision["field"])
    for visits in uses.values():
        visits.sort()
    report = []
    for pick, line in zip(picks, raw):
        field, g = pick["field"], pick["group"]
        if g >= len(entries) or entries[g][2] < 1 or pick["chosen"] != pick["default"]:
            raise ValueError("require passive decisions")
        ids = list(map(int, line.split()[16:20]))
        protected = {players[side + c//2][1] for c in ids if 2 <= c < 64 and not c % 2
                     for side in (0, 32)}
        candidates = []
        for j, (resident, used, active) in enumerate(pick["slots"]):
            kind, size = slots[j][1], slots[j][3]
            if active or entries[g][1] not in (kind, 2) or entries[g][2] > size:
                continue
            rank = (0, size, 0) if resident == EMPTY else (1, int(resident in protected), used)
            candidates.append((rank, j, resident))
        if not candidates or min(candidates)[1] != pick["chosen"]:
            raise ValueError(f"replacement mismatch at {field}")
        rank, slot, old = min(candidates)
        def future(group):
            visits = uses[group]
            i = bisect_right(visits, field)
            return visits[i] if i < len(visits) else None
        if old != EMPTY and future(old) is not None:
            alternatives = [(r, future(r)) for score, j, r in candidates
                            if j != slot and score[:2] == rank[:2] and
                            field not in uses[r] and (future(r) or last+1) > future(old)]
            report.append((field, g, old, future(old), alternatives))
    return report

