"""Measure persistent differences in two unsynchronized sets of RGB24 stills.

The caller checks provenance, scene and crop. Only a reference pixel with
the same nonblack RGB in every retained frame is eligible. This measures
sampled agreement, never appearance between samples or a playable return.
"""


def compare(reference, observed, width, height):
    if any(type(n) is not int or n < 1 for n in (width, height)):
        raise ValueError("invalid dimensions")
    reference, observed = tuple(reference), tuple(observed)
    for frames in (reference, observed):
        if len(frames) < 2 or any(type(f) is not bytes or len(f) != width * height * 3
                                  for f in frames):
            raise ValueError("need multiple complete RGB24 samples per source")
    eligible = black = matching = 0
    rows = {}
    mask = 0xf0f0f0
    for offset in range(0, len(reference[0]), 3):
        rgb = reference[0][offset:offset + 3]
        if rgb == b'\0\0\0' or any(f[offset:offset + 3] != rgb for f in reference[1:]):
            continue
        eligible += 1
        values = [int.from_bytes(f[offset:offset + 3], "big") for f in observed]
        if not any(values):
            black += 1
            y = offset // (3 * width)
            rows[y] = rows.get(y, 0) + 1
        elif all(v and (v & mask) == (int.from_bytes(rgb, "big") & mask) for v in values):
            matching += 1
    return dict(eligible=eligible, always_black=black, black_by_row=rows,
                matching_high_bits=matching, other=eligible - black - matching)
