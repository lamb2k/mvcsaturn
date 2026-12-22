# SPDX-License-Identifier: MIT
# Copyright (c) 2026 SH2ZAM Contributors.
"""Relocate offline SH-2 observer PCs across two flat, linked text images.

Supply named symbol addresses, explicit reference PC to symbol associations
and (load address, bytes) pairs. Check the instruction and two following
words by default. Equal bytes cannot prove equivalent control flow or
PC-relative references. Review those separately before trusting a probe.
"""


def relocate(probes, reference, candidate, before, after, *, words=3):
    """Return candidate PC -> reference PC, rejecting ambiguous mappings."""
    if type(words) is not int or words < 1 or not probes:
        raise ValueError("invalid instruction window or empty probe set")

    def window(image, pc, base):
        load, data = image
        end = pc + 2 * words
        if not (0 <= load <= base <= pc < end <= min(load + len(data), 1 << 32)):
            raise ValueError("probe outside text or before symbol")
        if (pc | base | load) & 1:
            raise ValueError("unaligned SH-2 address")
        return data[pc - load:end - load]

    result = {}
    for pc, name in probes.items():
        if name not in reference or name not in candidate:
            raise ValueError(f"missing symbol {name}")
        moved = candidate[name] + pc - reference[name]
        if moved in result:
            raise ValueError(f"duplicate relocated PC {moved:#x}")
        if window(before, pc, reference[name]) != window(after, moved, candidate[name]):
            raise ValueError(f"instruction mismatch at {name}+{pc-reference[name]:#x}")
        result[moved] = pc
    return result
