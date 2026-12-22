"""Check Ymir drive play requests in a closed MvC ladder or short-route log.

A logged play request establishes a range, not guest consumption or execution.
Track/index commands are separate from absolute FAD reads of track 1.
"""
import re
from typing import NamedTuple


class Play(NamedTuple):
    track: int
    start: int
    sectors: int | None
    warnings: int
    ended: int


def _one(pattern, text):
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError("expected one " + pattern)
    return matches[0]


def parse(text, tracks):
    """tracks maps one-based numbers to (first FAD at index 01, sector count)."""
    initial, *requests = text.split("Play parameters:")
    if not requests or any(k in initial for k in ("FAD range ", "Could not read sector",
                                                  "Reset playback position to ")):
        raise ValueError("missing play request")
    result = []
    for block in requests:
        head = re.fullmatch(r" start=([0-9A-F]{6}) end=([0-9A-F]{6}) repeat=[0F]",
                            block.partition("\n")[0].rstrip("\r"))
        if not head:
            raise ValueError("unsupported play request")
        start, end = (int(v, 16) for v in head.groups())
        reset = int(_one(r"Reset playback position to ([0-9A-F]{6})\b", block), 16)
        if start & 0x800000:
            first, count = start & 0x7fffff, end & 0x7fffff
            low, length = tracks[1]
            a, b = _one(r"FAD range ([0-9A-F]{6}) to ([0-9A-F]{6})\b", block)
            if (not head[0].endswith("=0") or not (end & 0x800000) or not count
                    or first < low or first + count > low + length
                    or first != reset or (first, first + count - 1) != (int(a, 16), int(b, 16))
                    or "Track:Index range " in block):
                raise ValueError("inconsistent data read")
            track = 1
        else:
            track = start >> 8
            x, y = _one(r"Track:Index range (\d+):01-(\d+):99\b", block)
            if (track <= 1 or track not in tracks or (start & 255) != 1 or end != start + 98
                    or track != int(x) or track != int(y) or reset != tracks[track][0]
                    or "FAD range " in block):
                raise ValueError("inconsistent audio read")
            count = None
        position, kind = _one(r"Track:Index (\d+):01 ctl/ADR=(\d+)\b", block)
        if int(position) != track or kind != ("41" if track == 1 else "01"):
            raise ValueError("unexpected track type or position")
        result.append(Play(track, reset, count, block.count("Could not read sector"),
                           block.count("Playback ended")))
    return result


def overlaps(plays, start, sectors):
    if start < 0 or sectors <= 0:
        raise ValueError("invalid data interval")
    return [p for p in plays if p.track == 1 and p.start < start + sectors
            and start < p.start + p.sectors]
