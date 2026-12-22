"""Check repeated group 76 dispatches in a bounded cold replay probe.

The first corrected lookup must coincide with the old fatal dispatch.
Subsequent calls may repeat within a field. Require an intact lookup
and all five probe records on every call, without filtering by actor.
"""
from ladder_replay import partner_branch


def repeated_case(match, fatal, identity, rows, lookup, steps):
    """Use verified (offset, opcode, registers) tuples for the linked overlay.

    Intended for a trace ending in the case-6 loop. Reject a later state
    transition inside the probe window pending separate verification.
    """
    base = identity["base"]
    if identity["index"] != 6 or len(steps) != 5:
        raise ValueError("expected the fourth case and five probes")
    order = [lookup, *steps]
    offsets = {offset for offset, _, _ in order}
    if len(offsets) != len(order) or any(
            offset < 0 or offset & 1 or not 0 <= op <= 65535
            for offset, op, _ in order):
        raise ValueError("invalid probe sites")
    if any(a["field"] > b["field"] for a, b in zip(rows, rows[1:])):
        raise ValueError("unordered trace")
    begin = next((j for j, r in enumerate(rows) if r["index"] == 6), None)
    if begin is None or rows[begin]["field"] != fatal["field"]:
        raise ValueError("first fourth-case lookup differs from the original stop")
    for row in rows[:begin]:
        offset = (row["pc"] & 0xfffffff) - base
        if row["index"] not in (0, 2, 4) or offset in offsets - {lookup[0]}:
            raise ValueError("orphan branch before the lookup")
    if (len(rows) - begin) % len(order):
        raise ValueError("incomplete final branch")
    seen = set()
    for index in range(begin, len(rows), len(order)):
        block = rows[index:index + len(order)]
        signature = tuple(tuple(sorted(row.items())) for row in block)
        if signature in seen:
            raise ValueError("duplicate transaction")
        seen.add(signature)
        if block[-1]["field"] > block[0]["field"] + 1:
            raise ValueError("split transaction")
        for row, (offset, op, registers) in zip(block, order):
            if ((row["pc"] & 0xfffffff) != base + offset or row["op"] != op
                    or any(row.get(k) != v for k, v in identity.items())
                    or any(row.get(k) != v for k, v in registers.items())):
                raise ValueError(f"invalid dispatch at row {index}")
    # Only the first transaction must precede the next gameplay sample.
    partner_branch(match, fatal, identity, rows[begin + 1:begin + len(order)], steps)
    return dict(first=rows[begin]["field"], last=rows[-1]["field"], calls=len(seen))
