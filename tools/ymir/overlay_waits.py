"""Join MVC2296 low-RAM decisions to completed dispatches and sampled waits.

Use the unmodified four-slot Classic control only. choices96 and over C
records use the field before r.frame(), trace.tsv uses the completed field.
An asserted request is sampled occupancy, not exclusive CPU stall time.
"""


def change_gaps(trace, key, *, minimum=1):
    """Yield pairs of actual change fields, excluding incomplete edge holds.

    The first sample establishes a value, not a change. Count pending
    samples separately and state which interval endpoints are included.
    """
    previous = start = None
    for row in trace:
        if previous is not None:
            if row["field"] != previous["field"] + 1:
                raise ValueError("missing or duplicate field")
            if row[key] != previous[key]:
                if start is not None and row["field"] - start >= minimum:
                    yield start, row["field"]
                start = row["field"]
        previous = row


def demand_windows(choices, calls, trace, targets, slots):
    """Return (decision field, dispatch field, group, slot) for target demands.

    Pass numeric rows without record prefixes, integer trace dictionaries,
    expected group-to-entry offsets and slot-to-(address, capacity) pairs.
    The trace must cover the decisions and contain no other pending target
    requests. Call and decision inputs must retain their original order.
    """
    if not calls or not trace or not targets or not choices:
        raise ValueError("empty capture")
    by_serial = {}
    previous = None
    for row in calls:
        if len(row) != 10:
            raise ValueError("bad dispatch width")
        field, _, serial, loads = row[:4]
        if previous is not None and (serial != previous[2] + 1 or
                                     field < previous[0] or loads < previous[3]):
            raise ValueError("broken dispatch sequence")
        by_serial[serial] = row
        previous = row

    windows = []
    last_serial, last_end = calls[0][2] - 1, trace[0]["field"] - 1
    for start, serial, group, slot, proposed, enabled, reads in choices:
        call = by_serial.get(serial)
        prior = by_serial.get(serial - 1)
        if (enabled or serial <= last_serial or start < last_end or
                call is None or prior is None or start > call[0] or
                call[3] != prior[3] + 1 or tuple(call[4:6]) != (group, slot) or
                call[9] != group or slot not in slots):
            raise ValueError("unmatched control decision")
        last_serial, last_end = serial, call[0]
        if group in targets:
            if call[8] != targets[group] or start == last_end:
                raise ValueError("wrong entry or empty wait")
            windows.append((start, last_end, group, slot))

    expected = {f: (g, *slots[s]) for start, end, g, s in windows
                for f in range(start + 1, end + 1)}
    for f, sample in enumerate(trace, trace[0]["field"]):
        if sample["field"] != f:
            raise ValueError("missing or duplicate field")
        observed = None
        if sample["ovl"] == 1 and sample["sat_ovl_g"] in targets:
            observed = (sample["sat_ovl_g"], sample["sat_ovl_dst"], sample["sat_ovl_cap"])
        if expected.pop(f, None) != observed:
            raise ValueError(f"request disagreement at field {f}")
    if expected or last_end > trace[-1]["field"]:
        raise ValueError("truncated trace")
    return windows
