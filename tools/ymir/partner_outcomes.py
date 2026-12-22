"""Follow previously missed keys through the linked MVC1439 sprite loop.

The command increment is pre-submit. It cannot establish VDP1 completion
or displayed pixels. Repeated no-slot results need not invoke tile_fetch.
"""
from collections import Counter, defaultdict, deque
import struct

ROW = struct.Struct("<10I")


def check(data, events, origins, *, end=15500):
    """Use verified same-run stage8_extension events and origins."""
    if not data or len(data) % ROW.size or len(data) > 100000 * ROW.size:
        raise ValueError("invalid outcome length")
    first = {}
    # first67 retains the first ordinal even when eviction causes another
    # fetch. Each draw miss still needs its own matching no-slot row.
    required = defaultdict(deque)
    for n, (event, origin) in enumerate(zip(events, origins, strict=True), 1):
        key = event["key"]
        if (origin["key"], origin["field"]) != (key, event["field"]):
            raise ValueError("wrong origin")
        ordinal = first.setdefault(key, n)
        if not origin["prefetch"]:
            required[ordinal].append(n)
    seq, field, draw, index = 0, 5709, -1, 0
    counts = Counter()
    seen = set()
    for order, start, stop, picture, n, key, cmd, result, reg, ptr in ROW.iter_unpack(data):
        if (not seq < order or not field <= start <= stop < end or picture < draw
                or (picture == draw and cmd < index) or not 0 <= cmd <= 1000
                or ptr % 32 or result > 2 or first.get(key) != n):
            raise ValueError("invalid tile outcome")
        event = events[n - 1]
        if stop < event["field"] or picture < event["draws"]:
            raise ValueError("outcome before miss")
        if result == 0 and reg != 65535 or result == 1 and cmd >= 1000 or result == 2 and cmd != 1000:
            raise ValueError("wrong slot or command limit")
        if required.get(n):
            pending = required[n][0]
            miss = events[pending - 1]
            if picture == miss["draws"] and start <= miss["field"] <= stop and result == 0:
                required[n].popleft()
            elif pending == n or picture > miss["draws"] or start > miss["field"]:
                raise ValueError("missing draw skip")
        group = "repeat" if n in seen else "after_prefetch" if origins[n - 1]["prefetch"] else "first_draw"
        counts[group, ("no_slot", "command", "full")[result]] += 1
        seen.add(n)
        seq, field, draw, index = order, stop, picture, cmd + int(result == 1)
    if any(required.values()):
        raise ValueError("unmatched draw misses")
    return dict(keys=len(seen), outcomes={f"{g}_{k}": v for (g, k), v in counts.items()})
