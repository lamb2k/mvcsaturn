"""Check the first ST00 placement against a VDP2 dump, then model subsequent
writes in a byte-addressed copy. Requires replay_st00 with assertions enabled.
Only the first placement is observed. No display timing or palette RAM proof.
"""
import struct
import sys
from pathlib import Path

import convert
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kit/tools"))
import vdp2_cycle_check as cycles

from scroll_view import scroll3_name, visible_quadrant


def check_cycles(pack, addresses):
    """Validate the packed stage, then propose timings for the larger window.

    No pack mutation. The caller must separately check live ownership,
    register writes and any enabled text layer before displaying these slots.
    """
    chars = [list(struct.iter_unpack(">II", pack[o:o+32])) for o in (88, 176, 264)]
    regs = dict(struct.iter_unpack(">HH", pack[296:392]))
    words = [regs[i] for i in range(16, 32, 2)]
    assert regs[14] == 0x1300 and regs[32] == 7
    assert words == convert.cycle_words({"chars": chars})
    assert addresses[:622] == [a for base, size in chars[2]
                               for a in range(base, base + size, 128)]
    assert addresses[622:] == (list(range(0x6df00, 0x7fe00, 128)) +
                               list(range(0x18000, 0x1c000, 128)))

    def judge(pattern):
        layers = {}
        for i in range(3):
            banks = convert.banks_of_chars({"chars": chars}, i)
            layers[f"nbg{i}"] = dict(colours=16, reduction=1, map_banks=["A0"],
                                     cell_banks=[("A0", "A1", "B0", "B1")[b]
                                                 for b in sorted(banks)])
        profiles = {str(m): [i for i in range(3) if m & (1 << i)] for m in range(1, 8)}
        spec = dict(ramctl=regs[14], layers=layers, profiles=profiles)
        return cycles.check_spec(spec, pattern)[:2]

    assert judge(words) == ([], [])
    chars[2].extend([(0x6df00, 0x7fe00 - 0x6df00), (0x18000, 0x4000)])
    errors, warnings = judge(words)
    assert len(errors) == 4 and not warnings
    assert all("NBG2" in e and "A0" in e for e in errors)
    proposed = convert.cycle_words({"chars": chars})
    assert [(i, a, b) for i, (a, b) in enumerate(zip(words, proposed)) if a != b] == [
        (1, 0xffef, 0xffe6)]
    assert judge(proposed) == ([], [])
    print("ST00 expanded layout requires A0U 0xffef -> 0xffe6 (static check only)")


def check_vram(vram, addr, pubs, ev, slots, order, static, data, seed, serial,
               observed, eligible):
    """Replay from the last static picture before the first dynamic load."""
    assert len(vram) == len(observed) == 524288 and len(addr) == 1324
    mem = bytearray(vram)

    def cell(j):
        return mem[addr[j]:addr[j] + 128]

    assert all(cell(j) == data[j] for j in range(static))
    owners = list(range(static)) + [None] * (len(addr) - static)
    ids = {k: i for i, k in enumerate(order)}

    def identity(k):
        return k + 32768 if k < static else ids[k]

    backup = {j: bytes(cell(j)) for j in eligible}
    for j, i in enumerate(sorted(seed), static):
        owners[j] = order[i]
        mem[addr[j]:addr[j] + 128] = data[order[i]]

    shadows = (t for _, t in ev if t is not None)
    last = {}
    total = restored = views = shown = replacements = extra = 0
    borrowed = set()
    for publication, shadow, line in zip(pubs, shadows, slots[:-1], strict=True):
        event, need, refs, _, _, writes = publication
        loc = dict(zip(sorted(need, key=identity), map(int, line.split()), strict=True))
        assert len(set(loc.values())) == len(loc)
        if event[3] < serial:
            assert all(owners[j] == k for k, j in loc.items())
            continue
        x, y = shadow[:2]
        views += 1
        for k, j in loc.items():
            assert 0 <= j < len(addr)
            if owners[j] == k:
                continue
            if k < static:
                assert j == k
                restored += 1
            elif j < static:
                assert j in backup
                borrowed.add(j)
            mem[addr[j]:addr[j] + 128] = backup[k] if k < static else data[k]
            owners[j] = k
            total += 1
        if views == 1:
            assert event[3] == serial and total > 0
            for j, a in enumerate(addr):
                assert cell(j) == observed[a:a + 128], j

        # Apply original writes, substitute effect names, then read the
        # character address back from the map to check the referenced bytes.
        dirty = dict(writes)
        for dst, word in writes:
            struct.pack_into(">I", mem, dst, word)
        for i, (dst, (k, flip, bank, _, miss)) in enumerate(refs.items()):
            visible = visible_quadrant(i, x, y)
            if miss and not visible:
                last[i] = None
                continue
            j = loc[k]
            if miss and (dst in dirty or last.get(i) != (dst, j)):
                struct.pack_into(">I", mem, dst, scroll3_name(addr[j], flip, bank))
                extra += dst not in dirty
            last[i] = (dst, j) if miss else None
            if not visible:
                continue
            word = struct.unpack_from(">I", mem, dst)[0]
            a = (word & 65535) * 32
            assert (word >> 30, (word >> 16) & 127) == (flip, bank), (event, i, dst, word)
            assert a == addr[j] and mem[a:a + 128] == data[k], (event, i, dst, k, j, a)
            shown += 1
            if miss and data[k] != data[0]:
                replacements += 1
    assert views and shown and replacements
    print("views", views, "visible", shown, "nonblank replacements", replacements,
          "extra", extra, "copies", total, "restores", restored, "borrowed", len(borrowed))
    print("still borrowed", sum(owners[j] != j for j in range(static)))
