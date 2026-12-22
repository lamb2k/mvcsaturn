"""Compare field-end snapshots at two verified first routed deliveries."""
from fight_entry import SLOTS


# Only the archived 8db0f261 Stage 3 fixture, never a general game default.
STAGE3_REFERENCE = dict(stage=3, team1=0x120018, team2=0x14000e,
                        point1=0xff3000, point2=0xff3400, helper1=28, helper2=76,
                        p0hp=144, p1hp=144, p2hp=144, p3hp=144,
                        p0uses=9, p1uses=8, p2uses=9, p3uses=8)


def snapshot(row):
    def read(key, limit=65535):
        value = row.get(key)
        if type(value) is not int or not 0 <= value <= limit:
            raise ValueError("missing or invalid " + key)
        return value

    if read("mode") != 8:
        raise ValueError("outside fight")
    state = {"stage": read("stage")}
    for side in (1, 2):
        pair = SLOTS[2*side-2:2*side]
        point = read(f"point{side}", 0xffffffff)
        reserve = read(f"reserve{side}")
        if point not in pair or reserve != (pair[1-pair.index(point)] & 65535):
            raise ValueError(f"invalid P{side} point/reserve")
        state[f"point{side}"] = point
        team = read(f"team{side}", 0xffffffff)
        helper = read(f"helper{side}")
        # Trace fighter columns are in physical order P1, P2, P1, P2.
        for i, fighter in zip((side-1, side+1), (team >> 16, team & 65535)):
            if read(f"p{i}x52") != fighter or read(f"p{i}x9c") != helper:
                raise ValueError(f"inconsistent fighter or helper in slot {i}")
            state[f"p{i}hp"] = read(f"p{i}x270")
            state[f"p{i}uses"] = read(f"p{i}x2c6") >> 8
        state[f"team{side}"] = team
        state[f"helper{side}"] = helper
    return state, read("timer"), [read(f"p{i}x2c6") & 255 for i in range(4)]


def compare(trace, take_field, play_field, requester, *, expected=None):
    """Check paired starts only. No verdict on profile, clock or full restore."""
    if (any(type(x) is not int for x in (take_field, play_field, requester))
            or not 0 < take_field < play_field or requester not in (1, 2)):
        raise ValueError("invalid opening boundaries")
    rows = [r for r in trace if r.get("field") in (take_field, play_field)]
    if len(rows) != 2:
        raise ValueError("missing or duplicate opening")
    for i, (row, field) in enumerate(zip(rows, (take_field, play_field))):
        for key, target in (("field", field), ("clip_route", requester+2*i),
                              ("clip_epoch", i+1)):
            if type(row.get(key)) is not int or row[key] != target:
                raise ValueError("wrong opening " + key)
    start, timer, low = snapshot(rows[0])
    replay, later, other = snapshot(rows[1])
    changes = [k for k in start if start[k] != replay[k]]
    if changes:
        raise ValueError("changed opening " + ", ".join(changes))
    if expected is not None and start != expected:
        raise ValueError("opening differs from expected setup")
    return dict(fields=[take_field, play_field], observed=start, reference_checked=expected is not None,
                timer_words=[timer, later], resource_low_bytes=[low, other])
