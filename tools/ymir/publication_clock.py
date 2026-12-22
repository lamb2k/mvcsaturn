"""Compare live and published counters on an admitted continuous observer span.

Call separately on each side of a restore. The caller verifies source hashes,
schema and restore boundaries. Rates use stereo output time, never screen FPS.
"""
from collections import Counter


def measure(rows, *, first, last, windows=(60, 500, 1500)):
    """Use (first, last] PCM lengths. Each row is a 65-column pixel sample."""
    windows = tuple(windows)
    if (type(first) is not int or type(last) is not int or not 0 <= first < last
            or any(type(w) is not int or w < 1 for w in windows)):
        raise ValueError("invalid span or window")
    offsets = []
    pairs = live_total = 0
    previous = None
    for field, row in enumerate(rows, first):
        if (field > last or len(row) != 65 or any(type(x) is not int for x in row)
                or row[0] != field or row[11] != field or row[16] not in (1474, 1476)
                or any(not 0 <= row[i] < 2**32 for i in (24, 33, 62, 63, 64))
                or row[61] != row[24] % 256
                or not 0 <= row[58] < 65536 or not 0 <= row[60] < 128
                or not 0 <= row[1] < 65536 or row[59] != row[1]):
            raise ValueError(f"invalid clock sample at {field}")
        live = (row[58] >> 8) & 127
        if previous is None:
            origin = row[24]
            initial = (live - row[60]) % 128
        else:
            live_step = (live - previous_live) % 128
            tick = row[24] - previous[24]
            if (live_step > 8 or tick != (row[60] - previous[60]) % 128
                    or (row[1] - previous[1]) % 65536 > 5
                    or any(row[i] < previous[i] for i in (33, 62, 63, 64))):
                raise ValueError(f"clock discontinuity at {field}")
            live_total += live_step
            pairs += row[16] // 2
        published = row[24] - origin
        offset = initial + live_total - published
        if offset != (live - row[60]) % 128:
            raise ValueError(f"ambiguous counter offset at {field}")
        offsets.append(offset)
        previous, previous_live = row, live
    if len(offsets) != last - first + 1:
        raise ValueError("incomplete span")
    return dict(first=first, last=last, pairs=pairs, published=published,
                live=live_total, published_hz=published * 44100 / pairs,
                live_hz=live_total * 44100 / pairs, offsets=dict(Counter(offsets)),
                max_difference=max(offsets) - min(offsets),
                windows={w: max(abs(x-y) for x, y in zip(offsets, offsets[w:]))
                         for w in windows if w < len(offsets)})
