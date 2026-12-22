"""Replay the two-player portion of MVC1992 on the MVC1439 Classic link.

The poll offset follows MVC2018 selection. Matching deliveries establish
the controller sequence only. Check actor reads and actual dispatch too.
"""
from callback_route import route, START, END

FIRST = 2382
FIRST_POLL = 3995
FIRST_COUNTER = 3613
FIRST_HEAD = 3604
# Right, Left, Down, Up, X, Y, Z, A, B, C after Saturn pad decoding.
WIRES = (15, 14, 13, 12, 6, 5, 4, 10, 8, 9)


def fight(player, *, without_hk=False, charged=False, reverse=False):
    """Yield both ten-bit arcade masks, starting at MVC1992 frame 2382.

    The charged schedule uses the P2 control to build meter, then
    96 neutral deliveries. It is a separate reachability experiment.
    """
    if reverse and not charged:
        raise ValueError("reverse is only for the meter-building schedule")
    payload = route(2 if charged else player, without_hk=charged or without_hk)
    if player not in (1, 2):
        raise ValueError("unknown side")
    changes = dict(tuple(map(int, line.split())) for line in payload.splitlines()[:-1])
    cut = START + 6 * 29 if charged else END + 1
    word = 0
    for frame in range(1, cut):
        word = changes.get(frame, word)
        if frame >= FIRST:
            if word & 15 or word >> 24:
                raise ValueError("non-gameplay action")
            yield (word >> 4) & 1023, word >> 14
    if charged:
        yield from [(0, 0)] * 96
        horizontal = player if reverse else 3 - player
        buttons = 64 if without_hk else 576
        sequence = ([4]*4 + [horizontal | 4]*2 + [horizontal]*2 +
                    [horizontal | 8 | buttons]*2 + [buttons]*2 + [0]*17)
        for mask in sequence * 22:
            yield (mask, 0) if player == 1 else (0, mask)
        yield from [(0, 0)] * 142


def raw_pad(pair):
    """Active-low two-port Saturn word for one poll in this experiment."""
    if len(pair) != 2 or any(not 0 <= x < 1024 for x in pair):
        raise ValueError("expected two ten-bit masks")
    return 0xffffffff ^ sum(1 << (16*side + bit)
                            for side, mask in enumerate(pair)
                            for i, bit in enumerate(WIRES) if mask & (1 << i))


def check_fight(samples, player, **options):
    """Check a complete slice of practice_delivery.deliveries at a fixed origin."""
    expected = list(fight(player, **options))
    if len(samples) != len(expected):
        raise ValueError("incomplete or extra fight inputs")
    for i, (sample, pair) in enumerate(zip(samples, expected)):
        held = tuple((x & 127) | ((x & 896) << 1) for x in pair)
        if (sample.counter != FIRST_COUNTER + i or sample.head != FIRST_HEAD + i or
                sample.held != held or sample.raw != raw_pad(pair)):
            raise ValueError(f"controller difference at poll {FIRST_POLL+i}")
    return len(samples)
