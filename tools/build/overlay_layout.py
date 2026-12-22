"""Budget fixed overlay slots for whole-sector GFS reads."""
import struct
from itertools import combinations


def fighter_fit(groups, slots):
    """Count distinct four-group sets that cannot coexist in fixed low RAM.

    Run check_transfers separately for sector padding. This is a capacity
    bound only. A fitting set still depends on live calls and placement.
    """
    fighters = [i for i, group in enumerate(groups)
                if group.get("type") == "char" and group.get("kind") == 0]
    caps = sorted((cap for cap, _, kind in slots if kind == 0), reverse=True)
    total = missed = 0
    first = None
    for team in combinations(fighters, 4):
        total += 1
        # Every region group can use any sufficiently large region slot.
        needs = sorted((groups[i]["need"] for i in team), reverse=True)
        if len(caps) < 4 or any(n > cap for n, cap in zip(needs, caps)):
            missed += 1
            if first is None:
                first = team
    return total, missed, first


def classic_title_split(slots, groups):
    """Recognize the MVC928 fixed-slot trial, including its title deposits.

    Replay only the empty-slot prefix of ovl_pick1. The two explicit
    deposits use the destinations in title_preload.h. Later evictions
    and actual sector padding need separate runtime and link checks.
    """
    if len(slots) != 13 or len(groups) != 240:
        return False
    region = [(53248, 0x22c1e0, 0), (43792, 0x2391e0, 0),
              (42992, 0x243cf0, 0), (40544, 0x24e8e0, 0)]
    if slots[:4] != region:
        return False
    base = 0x2787000
    for slot, kib in zip(slots[4:], (16, 16, 16, 10, 16, 16, 16, 16, 6)):
        if slot != (kib * 1024, base, 1):
            return False
        base += kib * 1024
    used = set()
    for group, target in ((237, 4), (20, 3), (236, 5), (238, 6), (67, 7),
                          (234, 8), (239, 9), (27, 10), (21, 2), (69, 11)):
        need = groups[group]["need"]
        kind = groups[group].get("kind", 2)
        if need <= 0 or need % 16 or kind != slots[target][2]:
            return False
        eligible = [(cap, i) for i, (cap, _, k) in enumerate(slots)
                    if i not in used and kind == k and need <= cap]
        if group in (21, 69):
            if (slots[target][0], target) not in eligible:
                return False
        elif not eligible or min(eligible)[1] != target:
            return False
        used.add(target)
    return True


def transfer_size(size):
    if size <= 0:
        raise ValueError("empty overlay")
    return (size + 2047) & ~2047


def window_pages(kib):
    if not kib or min(kib) <= 0:
        raise ValueError("invalid cartridge slot size")
    return (sum(kib) + 3) // 4


def fixed_region(start, limit, capacities, gaps=None):
    """Keep logical caps and stable bases. Validate actual spans after linking.

    Gaps are bytes after each non-final slot. The last transfer may use
    spare bytes up to limit. Estimated needs include unused link headroom.
    """
    if gaps is None:
        gaps = [0] * max(0, len(capacities)-1)
    if len(gaps) != max(0, len(capacities)-1) or any(x < 0 or x % 16 for x in gaps):
        raise ValueError("expected one nonnegative 16-byte-aligned gap between each pair of slots")
    slots = []
    for cap, gap in zip(capacities, [*gaps, 0]):
        if cap <= 0 or cap % 16:
            raise ValueError("invalid slot capacity")
        slots.append((cap, start, 0))
        start += cap + gap
    if start > limit:
        raise ValueError(f"sector-padded overlay region exceeds low RAM by {start-limit} bytes")
    return slots, start


def check_transfers(image, groups, slots, region_limit):
    """Check every eligible fixed destination against actual linked file sizes."""
    if (len(image) < 4096 or image[:4] != b"OVLE" or len(groups) > 511
            or struct.unpack_from(">I", image, 4)[0] != len(groups)):
        raise ValueError("bad overlay directory")
    for i, g in enumerate(groups):
        sector, size = struct.unpack_from(">II", image, 8 + 8*i)
        span = transfer_size(size)
        if sector < 2 or size < 16 or size > g["need"] or sector*2048 + span > len(image):
            raise ValueError(f"invalid overlay extent for group {i}")
        fits = False
        for j, (cap, base, kind) in enumerate(slots):
            if g.get("kind", 2) not in (kind, 2) or cap < g["need"]:
                continue
            fits = True
            space = cap
            if kind == 0:
                end = min([region_limit] + [b for _, b, k in slots if k == 0 and b > base])
                space = end - base
            if span > space:
                raise ValueError(f"group {i} in slot {j} crosses boundary by {span-space} bytes")
        if not fits:
            raise ValueError(f"group {i} has no eligible slot")
