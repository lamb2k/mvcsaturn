"""Host-only ST02 capacity and name replay. Set STG_WORK as for convert.

Use the original ST02.BIN, its own plus.sym and one capture directory.
Read original writes in order, keep all native slots and protect queued
views. Source patterns are available on the host for free. This cannot
establish delivery, runtime memory fit, display timing or final pixels.
"""
import argparse
import csv
import hashlib
from pathlib import Path
import struct
import sys

import convert
import stage_gate
from super_opening import extend_st02, unpack

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ymir"))
import scroll_view as sv


def check_banks(packed):
    """Additional A0 slots are for dynamic transfer, outside pack extents."""
    chars = [list(struct.iter_unpack(">II", packed[i:i+32])) for i in (88, 176, 264)]
    regs = dict(struct.iter_unpack(">HH", packed[296:392]))
    words = [regs[i] for i in range(16, 32, 2)]
    assert regs[14] == 0x1300 and regs[32] == 7
    assert words == convert.cycle_words({"chars": chars})
    assert chars[1][0] == (0x60000, 0xfc80) and chars[2][-1] == (0x6fc80, 44928)
    chars[2][-1] = (0x6fc80, 0x7fe00 - 0x6fc80)
    chars[2].append((0x18000, 0x4000))
    plan = stage_gate.Pack.from_parts("ST02-replay", regs, chars)
    spec = plan.spec()
    spec["profiles"] = {str(m): [i for i in range(3) if m & (1 << i)] for m in range(1, 8)}
    errors, warnings = stage_gate.CY.check_spec(spec, words)[:2]
    assert len(errors) == 4 and not warnings and all("A0" in e and "NBG2" in e for e in errors)
    proposed = convert.cycle_words({"chars": chars})
    assert [(i, a, b) for i, (a, b) in enumerate(zip(words, proposed)) if a != b] == [
        (1, 0xffef, 0xffe6)]
    assert stage_gate.CY.check_spec(spec, proposed)[:2] == ([], [])
    plan.regs[18] = 0xffe6
    assert not stage_gate.judge_source(Path(__file__).resolve().parents[2] / "saturn", [plan])[0]
    return [a for start, size in chars[2][-2:] for a in range(start, start + size, 128)]


def destination(row, col, q):
    r, c = (row % 64)*2 + q//2, (col % 64)*2 + q%2
    plane = 2*(r//64) + c//64
    page = 2*((r//32) % 2) + (c//32) % 2
    return 0x8000 + plane*16384 + page*4096 + 4*(32*(r % 32) + c % 32)


def check(stage, symbols, route):
    if not __debug__:
        raise RuntimeError("assertions required")
    gfx = convert.C.Gfx()
    opening = extend_st02(stage, gfx)
    slots = check_banks(opening)
    native = {r[0]: r[1:] for r in struct.iter_unpack(">5H", stage[5468:11988])}
    base = [a for b, n in struct.iter_unpack(">II", stage[264:296]) for a in range(b, b+n, 128)]
    assert len(slots) == 643 and len(base) == 1848 and set(base).isdisjoint(slots)
    assert struct.unpack_from(">4I", stage, 248) == (0x8000, 0xc000, 0x10000, 0x14000)
    original = unpack(stage)[100544:]
    ids = {bytes(original[i:i+128]): i//128 for i in range(0, len(original), 128)}
    pool = convert.LayerPool(2, gfx)
    for c in sorted(native):
        pool.add_code(c)
    resident = {i: base[ids[convert.saturn_cells(b)]] for i, b in enumerate(pool.blobs)}
    assert set(resident.values()) == set(base)
    for c in range(0x14c2, 0x1520):
        pool.add_code(c)
    initial = list(range(len(base), len(pool.blobs)))
    assert len(initial) == 351
    assert unpack(opening)[-44928:] == pool.char_blob()[len(original):]
    syms = {w[2]: int(w[0], 16) for s in symbols.splitlines() if len(w := s.split()) == 3}
    with (route / "gate628.bin").open("rb") as stream:
        events = sv.gate_events(stream, name_pc=syms["_sat_v2g_name"],
                                publish_pc=syms["_sat_v2g_publish"])
        pubs = []
        pending = []
        misses = 0
        for event, shadow in events:
            if shadow is None:
                assert event[3] < 0x18000
                pending.append(event)
                continue
            x, y, stage_id, *tiles = shadow
            assert stage_id == 2 and 0xffffffff not in tiles
            refs, need = {}, set()
            for i, entry in enumerate(tiles):
                code, attr = divmod(entry, 65536)
                bank, flip = stage[456+(attr & 31)], (attr >> 5) & 3
                assert bank < 96
                pool.add_code(code)
                for q in range(4):
                    dst = destination(y//32 + i//13, x//32 + i%13, q)
                    old = native[code][q ^ flip] if code in native else 0
                    word = sv.scroll3_name(base[old & 16383], (old >> 14) ^ flip, bank)
                    key, orient = pool.table[code][q ^ flip]
                    visible = sv.visible_quadrant(i*4+q, x, y)
                    if visible and key not in resident:
                        need.add(key)
                    refs[dst] = word, key, flip ^ orient, bank, visible, code not in native, code, q ^ flip, flip
            assert len(refs) == 468
            writes = [w for w in pending if w[3] in refs]
            assert len(writes) == sum(w[3] >= 0x8000 for w in pending)
            for w in writes:
                assert refs[w[3]][0] == w[4]
                misses += refs[w[3]][5]
            applied = (writes[0] if writes else event)[6]
            pubs.append((event, applied, need, refs, pending, writes))
            pending = []
        assert pubs and not pending and misses
    with (route / "timed.tsv").open() as stream:
        timing = list(csv.DictReader(stream, delimiter=" "))
    assert int(timing[0]["field"]) <= pubs[0][0][0] <= pubs[-1][0][0] <= int(timing[-1]["field"])
    assert int(timing[-1]["scroll_missing"]) - int(timing[0]["scroll_missing"]) == misses

    # Queued views protect their old addresses through the first rear write.
    guards = list(sv.queue_guards((e[3], a, demand) for e, a, demand, *_ in pubs))
    frames = [pub[2] for pub in pubs]
    peak = max(len((g or set()) | f) for g, f in zip(guards, frames, strict=True))
    print(route.name, "attempts", len(pubs), "missing writes", misses, "peak slots", peak,
          "extra patterns", len(pool.blobs)-len(base), flush=True)
    if peak > len(initial):
        try:
            list(sv.placements(frames, peak-1, initial=initial, protected=guards))
        except ValueError as error:
            assert "needs" in str(error)
        else:
            raise AssertionError("undersized layout accepted")
    plans = sv.placements(frames, len(slots), initial=initial, protected=guards)
    art = [convert.saturn_cells(b) for b in pool.blobs]
    mem = bytearray(524288)
    locations = dict(zip(initial, slots[:len(initial)], strict=True))
    for key, a in (resident | locations).items():
        mem[a:a+128] = art[key]
    copies, queue = [], []
    known = set()
    verified = set()
    seen = replaced = nonblank = returns = 0
    prior_effect = False
    for (e, _, need, refs, pending, writes), guard, (loc, uploads) in zip(pubs, guards, plans, strict=True):
        pinned = {k: locations[k] for k in guard or ()}
        copies.append(len(uploads))
        for k in uploads:
            a = slots[loc[k]]
            assert a not in pinned.values()
            mem[a:a+128] = art[k]
            locations[k] = a
        assert all(mem[a:a+128] == art[k] for k, a in pinned.items())
        assert all(locations[k] == slots[j] for k, j in loc.items())
        assert len(set(loc.values())) == len(need)
        dirty = {w[3] for w in writes}
        for w in writes:
            struct.pack_into(">I", mem, w[3], w[4])
            known.add(w[3])
        extra = 0
        for dst, info in refs.items():
            expected, k, flip, bank, visible, missing, code, quadrant, source_flip = info
            if not visible and missing:
                continue
            a = resident[k] if k in resident else slots[loc[k]]
            word = sv.scroll3_name(a, flip, bank)
            if not missing:
                assert expected == word
            if dst not in known or struct.unpack_from(">I", mem, dst)[0] != word:
                extra += dst not in dirty
                struct.pack_into(">I", mem, dst, word)
                known.add(dst)
            if visible:
                seen += 1
                replaced += missing
                nonblank += missing and k != 0
                actual, = struct.unpack_from(">I", mem, dst)
                src = (actual & 65535) * 32
                assert (actual >> 30, (actual >> 16) & 127) == (flip, bank)
                assert src == a and mem[src:src+128] == art[k]
                identity = (code, quadrant, source_flip)
                if identity not in verified:
                    # Independently decode the VDP2 pattern after applying
                    # both canonical and source flips. No palette RAM claim.
                    y, x = (quadrant // 2)*16, (quadrant % 2)*16
                    original = gfx.tile(2, code)[y:y+16, x:x+16]
                    pens = convert.flip_variants(original)[source_flip]
                    assert sv.pattern_pens(mem, actual) == ((pens + 1) & 15).tobytes()
                    verified.add(identity)
        queue.append((e, extra, pending))
        effect = any(ref[5] for ref in refs.values())
        returns += prior_effect and not effect
        prior_effect = effect
    assert nonblank and returns and not prior_effect
    assert all(mem[a:a+128] == art[k] for k, a in resident.items())
    load = max(n for _, n in sv.name_queue_load(queue, gate_heads=True))
    print(route.name, "visible references", seen, "replacements", replaced, "nonblank", nonblank, "returns", returns,
          "copies", sum(copies), "peak copies", max(copies), "extra names", sum(n for _, n, _ in queue),
          "peak queue", load, "at first use", [(p[0][0], n) for p, n in zip(pubs, copies) if n])
    if max(copies) > 289:
        raise ValueError("above the prior ST00 copy screen")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("symbols", type=Path)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    for path in (args.stage, args.symbols, args.capture/"gate628.bin", args.capture/"timed.tsv"):
        print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())
    check(args.stage.read_bytes(), args.symbols.read_text(), args.capture)
