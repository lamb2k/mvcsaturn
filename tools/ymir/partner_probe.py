"""Preflight a partner-art experiment on MVC1125-format passive traces.

A matching setup and a complete synchronous disc read do not prove pack
admission, matched input history, or correct presentation. Check those
separately after verifying capture receipts and exact media.
"""
import csv
from itertools import chain

import loader_window
import object_tiles


def dedicated_pack(selector, members, *, picks, side, expected, second=False,
                   juggernaut=False, pure_fur=False, jubilee=False):
    """Check the diagnostic slots against observed P1/P2 roulette words.

    Use the linked MVC_PARTNER_ART value and the verified ISO member names.
    This identifies a possible request for one side, never tile coverage.
    """
    # saturn/gfx/partner_art.h. Both players share REG_PARTNER.
    slots = {1: (0x20, "MX52.BIN"), 2: (0x48, "MX53.BIN"), 3: (0x24, "MX54.BIN")}
    if type(selector) is not int or selector not in slots:
        raise ValueError("disabled or unknown partner selector")
    if (type(side) is not int or side not in (1, 2) or len(picks) != 2
            or any(type(p) is not int or p not in range(0, 0x58, 4) for p in picks)):
        raise ValueError("expected side 1 or 2 and two roulette words")
    if type(expected) is not int or picks[side - 1] != expected:
        raise ValueError("wrong partner on requested side")
    choices = (second, juggernaut, pure_fur, jubilee)
    if any(type(flag) is not bool for flag in choices) or sum(choices) > 1:
        raise ValueError("choose at most one second slot")
    if any(choices) and selector != 2:
        raise ValueError("second slot requires selector 2")
    inventory = [] if isinstance(members, (str, bytes)) else list(members)
    required = [slots[selector]]
    if second:
        required.append(slots[1])
    elif juggernaut:
        required.append((0x04, "MX56.BIN"))
    elif pure_fur:
        required.append((0x3c, "MX57.BIN"))
    elif jubilee:
        if inventory.count("MX30.BIN") != 1:
            raise ValueError("expected one MX30.BIN in the image")
        required.append((0x4c, "MX58.BIN"))
    for _, name in required:
        if inventory.count(name) != 1:
            raise ValueError(f"expected one {name} in the image")
    for pick, name in required:
        if pick == expected:
            return name
    pick, name = required[0]
    raise ValueError(f"selector {selector} requests {name} for {pick:#04x}, not {expected:#04x}")


def blank_conflicts(candidate, packs, nonblank, targets, *, overrides=()):
    """Check a partner pack against every possible earlier resident.

    Supply MVT6 length maps by file ID, including the proposed candidate.
    A missing entry or length one falls through. Length zero stops lookup.
    Compare (file ID, key) overrides for this selector with the full set
    of possible residents, even those absent from a particular recording.
    A collision is a risk, not evidence of co-residency or visible loss.
    """
    required = set(targets)
    if candidate not in packs or len(packs) < 2 or not required:
        raise ValueError("missing partner pack, comparison packs or targets")
    if any(type(k) is not int or not 0 <= k < len(nonblank) or not nonblank[k]
           for k in required):
        raise ValueError("expected nonblank source tiles")

    def length(table, key):
        size = table.get(key, 1)
        if type(size) is not int or not 0 <= size <= 255:
            raise ValueError("invalid MVT6 length")
        return size

    payload = {k for k in packs[candidate] if length(packs[candidate], k) > 1}
    if required != payload:
        raise ValueError("expected all partner payload keys")
    conflicts = {(file, k) for file, table in packs.items() if file != candidate
                 for k in required if length(table, k) == 0}
    skipped = set(overrides)
    return dict(conflicts=sorted(conflicts), unhandled=sorted(conflicts - skipped),
                stale=sorted(skipped - conflicts))


def _samples(lines):
    reader = csv.DictReader(lines, delimiter=" ")
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("missing or duplicate columns")
    previous = None
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("incomplete sample")
        field = int(row["field"])
        if previous is not None and field != previous + 1:
            raise ValueError("nonconsecutive fields")
        previous = field
        yield row


def setup(select, timed, *, teams, stage, partners):
    """Check first stage card, fight entry and every field to first active."""
    states = _samples(select)
    for card in states:
        if int(card["mode"]) == 8:
            raise ValueError("fight before stage card")
        if int(card["mode"]) == 4 and int(card["card"]):
            break
    else:
        raise ValueError("missing stage card")
    for first in states:
        if first["card"] != card["card"] or int(first["mode"]) not in (4, 8):
            raise ValueError("interrupted stage card")
        if int(first["mode"]) == 8:
            break
    else:
        raise ValueError("missing fight")
    samples = chain([first], states)
    for t in _samples(timed):
        s = next(samples, None)
        if s is None or (s["field"], s["gf"]) != (t["field"], t["gf"]):
            raise ValueError("unmatched selection and timing traces")
        if (int(s["mode"]) != 8 or s["card"] != card["card"] or int(s["stage"]) != stage
                or (int(s["team1"]), int(s["team2"])) != teams
                or int(t["partners"]) != partners):
            raise ValueError("wrong stage, teams or partner picks at " + s["field"])
        active = int(t["active"])
        if active:
            if active != int(s["field"]):
                raise ValueError("invalid active marker")
            return dict(card=int(card["field"]), fight=int(first["field"]),
                        active=active, gf=int(t["gf"]))
    raise ValueError("no active sample")


def transfer(lines, window, name, size):
    """Require one complete sector-aligned read sequence before active play."""
    if size <= 0 or size % 2048:
        raise ValueError("expected whole sectors")
    start, stop = window["card"], window["active"]
    trace = list(lines)
    spans = loader_window.file_spans(trace, start, stop)
    matches = [(a, b) for file, a, b in spans if file == name]
    if len(matches) != 1:
        raise ValueError("expected a single pack open")
    begin, end = matches[0]
    if begin <= start * 263 or end >= stop * 263:
        raise ValueError("pack crosses measurement boundary")
    total = 0
    opened = closed = False
    for r in csv.DictReader(trace, delimiter=" "):
        stamp = int(r["field"]) * 263 + (int(r["line"]) - 232) % 263
        if stamp < begin:
            continue
        if stamp > end:
            break
        op = int(r["op"])
        if not opened:
            if r["state"] != "begin" or op != 0 or r["name"] != name:
                continue
            opened = True
        if op not in (0, 1, 2):
            raise ValueError("expected sequential synchronous reads")
        if r["state"] == "begin":
            requested = int(r["sectors"]) * 2048
        elif op == 0 and int(r["result"]) != size:
            raise ValueError("unexpected pack size")
        elif op == 1:
            if int(r["result"]) != requested:
                raise ValueError("short read")
            total += requested
        elif op == 2:
            closed = int(r["result"]) == 0 and stamp == end
            break
    if not closed or total != size:
        raise ValueError("incomplete pack transfer")
    return dict(bytes=total, begin=begin, end=end)


def exposure(raw, count, targets):
    """Count target demand before clipping and occlusion. Require a full capture."""
    targets = set(targets)
    if not targets or any(not 0 <= code < 0x40000 for code in targets):
        raise ValueError("invalid target codes")
    if count < 1 or len(raw) != count * 8192:
        raise ValueError("incomplete SNAP window")
    seen = set()
    total = crop = samples = 0
    for start in range(0, len(raw), 8192):
        words = object_tiles.snapshot_words(raw[start:start+8192])
        before = total
        for key, (x, y, _, _) in object_tiles.tiles(words):
            if key in targets:
                seen.add(key)
                total += 1
                crop += -16 < x < 352 and -16 < y < 224
        samples += total != before
    return dict(unique=len(seen), missing=sorted(targets - seen),
                total=total, crop=crop, samples=samples)


def picture_change(before, after, placements):
    """Attribute one matched picture using earlier matched object lists.

    Supply two (VDP1 bytes, RGBA bytes) pairs after checking their hashes
    and timing, and one opaque_pixels(..., vdp1=True) map per candidate
    list. One list must cover every changed VDP1 word. Count a visible
    tile only when its owner is unique across all matching placements.
    """
    for raw, rgba in (before, after):
        if len(raw) != 512*256*2 or len(rgba) != 352*224*4:
            raise ValueError("wrong picture size")
    old, new = (memoryview(raw).cast("H") for raw in (before[0], after[0]))
    lhs, rhs = (memoryview(raw).cast("I") for raw in (before[1], after[1]))
    changed = {}
    for i, word in enumerate(new):
        if old[i] == word:
            continue
        x, y = i % 512, i // 512
        if x >= 352 or y >= 224:
            raise ValueError("VDP1 change outside crop")
        changed[x, y] = int.from_bytes(after[0][2*i:2*i+2], "big")
    visible = {(i % 352, i // 352) for i, color in enumerate(rhs) if lhs[i] != color}
    if not visible or not visible <= changed.keys():
        raise ValueError("empty or unrelated screen change")

    colors = {}
    for x, y in visible:
        word, color = changed[x, y], rhs[352*y+x]
        if colors.setdefault(word, color) != color:
            raise ValueError("inconsistent screen color")
    for (x, y), word in changed.items():
        if colors.get(word) != rhs[352*y+x]:
            raise ValueError("unverified equal screen color")

    owners = {pos: set() for pos in visible}
    fits = 0
    for placement in placements:
        if not changed.keys() <= placement.keys():
            continue
        match = {pos: {key for key, pen in placement[pos] if pen == word}
                 for pos, word in changed.items()}
        if all(match.values()):
            fits += 1
            for pos in visible:
                owners[pos].update(match[pos])
    if not fits:
        raise ValueError("no matching placement")
    return dict(words=len(changed), visible=len(visible), fits=fits,
                ambiguous=sum(len(ids) > 1 for ids in owners.values()),
                identified={k for ids in owners.values() if len(ids) == 1 for k in ids})
