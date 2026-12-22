"""Replay the read-only MVC1870c Stage 8 observer against the MVC1823 control.

Require matched route streams, linked image, observer and file hashes first.
A SNAP match is object demand before clipping, priority and presentation.
"""
import struct

import object_tiles

MISS = struct.Struct("<142I")
SERVICE = struct.Struct("<44I")


def check(raw, snaps, distinct, service, *, stage, picks, begin=5709, end=11000):
    """Return every miss with its actor samples, banked object demand and ready regions.

    Field numbers use the pre-RunFrame convention. The count at a service
    boundary excludes misses within that field. Reproduce chr_wanted_busy
    separately from total demand because busy requests skip sat_gfx_big.
    """
    if (len(raw) % MISS.size or len(snaps) != len(raw) // MISS.size * 8192
            or len(raw) > 2048 * MISS.size or len(service) % SERVICE.size
            or not begin <= 7000 < end):
        raise ValueError("incomplete capture")
    boundaries = [r for r in SERVICE.iter_unpack(service) if not r[0]]
    if [r[2] for r in boundaries] != list(range(7000, end)):
        raise ValueError("missing service fields")
    events = []
    settled = {}
    previous = begin
    for i, row in enumerate(MISS.iter_unpack(raw)):
        field, number, cpu, key, gf, snap_gf, scene, pair, job, draws, prior, nbig = row[:12]
        if (not previous <= field < end or number != i + 1 or cpu > 1 or key >= 0x40000
                or prior != i or nbig != len(settled)):
            raise ValueError("wrong counter, field or key")
        if events and gf < events[-1]["gf"]:
            raise ValueError("game clock reversed")
        if scene >> 16 != (8 << 8 | stage) or divmod(pair, 65536) != picks:
            raise ValueError("wrong stage or partners")
        if job != 0xffffffff and job >= 10:
            raise ValueError("invalid loader job")
        busy = job != 0xffffffff
        ready = []
        candidates = []
        for base in range(32, 142, 11):
            state, region, _, _, wait = row[base:base+5]
            if state > 5 or (state and region >= 58):
                raise ValueError("invalid loader slot")
            busy |= state == 5 or (state == 1 and not wait)
            if state == 2:
                ready.append(region)
                if row[base+5] <= key < row[base+6]:
                    candidates.append(region)
        if not busy:
            settled.setdefault(8 << 24 | key, None)
        words = object_tiles.snapshot_words(snaps[i*8192:(i+1)*8192])
        placements = [pos for code, pos in object_tiles.tiles(words) if code == key]
        actors = []
        for base in (12, 22):
            hi, lo, flags = row[base+2:base+5]
            actors.append(((hi << 16 | lo) & 0xffffff, flags & 255))
        events.append(dict(field=field, gf=gf, snap_gf=snap_gf, cpu=cpu, key=key,
                           draws=draws, actors=actors, placements=placements,
                           ready=ready, candidates=candidates, busy=busy))
        previous = field
    if distinct != b"".join(struct.pack("<I", k) for k in settled):
        raise ValueError("settled keys differ")
    count = 0
    for row in boundaries:
        while count < len(events) and events[count]["field"] < row[2]:
            count += 1
        if count != row[28]:
            raise ValueError("different field miss count")
        if count and events[count - 1]["gf"] > row[12]:
            raise ValueError("miss ahead of control clock")
        if count < len(events) and events[count]["gf"] < row[12]:
            raise ValueError("miss behind control clock")
    if events and events[-1]["field"] == end - 1:
        raise ValueError("last field lacks a closing control sample")
    return events
