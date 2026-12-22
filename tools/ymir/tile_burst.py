"""Audit a bounded SH-2 tile miss trace against the matching Classic image.

Each hexadecimal row records field, CPU (0 master, 1 slave), key, new
nmiss_total, snapshot mode, loader slot, then 10 Chr records in slot order.
A loader state is a snapshot at the counter write. No visibility verdict.
"""
from collections import Counter


def requests(lines, *, first, last, before, after):
    """The first field is exclusive. Require one write per counter increment."""
    if not 0 <= first < last or not 0 <= before <= after <= 0xffffffff:
        raise ValueError("invalid trace bounds")
    prev, counter = first, before
    for line in lines:
        values = [int(x, 16) for x in line.split()]
        if len(values) != 76 or any(v < 0 or v > 0xffffffff for v in values):
            raise ValueError("invalid miss row")
        field, cpu, key, count, mode, loader = values[:6]
        if not first < field <= last or field < prev or count != counter + 1 or count > after:
            raise ValueError("field or miss count mismatch")
        if cpu > 1 or mode > 255 or key >= 0x40000 or (loader != 0xffffffff and loader >= 10):
            raise ValueError("bad CPU, mode, key or loader")
        slots = []
        for pos in range(6, 76, 7):
            state, region, alt, wait, low, high, got = values[pos:pos+7]
            # A free slot retains old region and range words. Only state 2
            # promises valid lookup bounds.
            if state > 5 or (state and (region >= 58 or wait > 1)):
                raise ValueError("invalid slot state")
            if state == 2 and not low < high <= 0x40000:
                raise ValueError("invalid ready bounds")
            slots.append((state, region, alt, wait, low, high, got))
        prev, counter = field, count
        yield field, cpu, key, mode, loader, slots
    if counter != after:
        raise ValueError("truncated miss log")


def classify(key, slots, regions, packs, nonblank):
    """Classify known MVT6 holders. Preserve competing explanations."""
    if not 0 <= key < len(nonblank) or len(regions) != 58 or len(slots) != 10:
        raise ValueError("invalid lookup inputs")
    holders = tuple(sorted(i for i, table in packs.items() if table.get(key, 1) > 1))
    flags = set()
    for state, region, alt, wait, low, high, got in slots:
        if not state:
            continue
        file = regions[region]
        if file not in packs:
            if state == 2:
                raise ValueError("ready pack absent from inventory")
            flags.add("unindexed_slot")
            continue
        if state == 2 and low <= key < high and packs[file].get(key) == 0:
            flags.add("ready_blank")
        if file not in holders:
            continue
        if state == 2:
            flags.add("ready_payload" if low <= key < high else "outside_bounds")
        elif state == 1:
            flags.add("waiting_for_space" if wait else "wanted")
        else:
            flags.add({3: "refused", 4: "failed", 5: "building_tables"}[state])
    if not nonblank[key]:
        flags.add("source_blank")
    elif not holders:
        flags.add("no_mvt6_payload")
    elif flags <= {"ready_blank", "unindexed_slot"}:
        flags.add("other_pack")
    return holders, tuple(sorted(flags))


def audit(lines, regions, packs, nonblank, **bounds):
    totals, distinct, cpus, modes = Counter(), set(), Counter(), Counter()
    by_key = {}
    for field, cpu, key, mode, loader, slots in requests(lines, **bounds):
        holders, flags = classify(key, slots, regions, packs, nonblank)
        distinct.add(key)
        cpus[cpu] += 1
        modes[mode] += 1
        totals[flags] += 1
        row = by_key.setdefault((key, flags), dict(key=key, first=field, holders=holders,
                                                   flags=flags, count=0, loader_active=0))
        row["count"] += 1
        row["loader_active"] += int(loader != 0xffffffff)
    return dict(requests=sum(totals.values()), distinct=len(distinct), cpus=dict(cpus),
                modes=dict(modes), causes=[(flags, n) for flags, n in totals.most_common()],
                details=list(by_key.values()))
