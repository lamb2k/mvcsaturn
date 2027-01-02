import struct
import unittest
from unittest.mock import patch

from action_preload import block_sum, compact, layout, restore, screen
from program_slots import LIMITS
from slot_pressure import BASES


def snapshot(step, group, slot=None):
    state = " ".join(f"4:{b}:0:0" for b in BASES)
    call = ["group", 0, group, 0, 0] if slot is None else [
        "load", 0, group, BASES[slot], LIMITS[slot]]
    row = [100, step+1, *call, *([0]*9), state, "", "", ""]
    return ("\t".join(map(str, row))+"\n").encode()


class ActionPreload(unittest.TestCase):
    @patch("action_preload.BLOCKS", tuple(range(0, 28, 4)))
    def test_reconstruct_with_shared_neighbours(self):
        def block(k):
            data = bytearray(8192)
            struct.pack_into(">6H", data, 4, 2, 0, k+1, 4, 80, 516)
            data[16:2064] = bytes([k+1])*2048
            data[2064:2072] = b"repeated"
            struct.pack_into(">I", data, 0, block_sum(data[4:]))
            return bytes(data)
        original = [block(i) for i in range(7)]
        blob, stats = compact(b"".join(original))
        self.assertEqual((stats["occurrences"], stats["distinct"]), (14, 8))
        self.assertEqual(len(blob), 17*2048)
        self.assertEqual([restore(blob, i) for i in range(7)], original)
        damaged = bytearray(blob)
        damaged[struct.unpack_from(">H", blob, 128+48)[0]] ^= 1
        with self.assertRaisesRegex(ValueError, "Changed"):
            restore(damaged, 0)
        struct.pack_into(">H", damaged, 128+48, 10236)
        with self.assertRaisesRegex(ValueError, "split"):
            restore(damaged, 0)

    trace = snapshot(0, 6) + snapshot(845, 207) + snapshot(845, 14)
    sizes = {4: 32768, 6: 43008, 18: 32768}

    def test_fragments_and_first_overwrite(self):
        self.assertEqual(layout(0), [(0, 43008, 5), (1, 33552, 5), (3, 22112, 9)])
        self.assertEqual(layout(3)[-1], (2, 24560, 9))
        self.assertEqual(layout(3, blocks=True)[-1], (2, 28656, 7))
        sizes = self.sizes.copy()
        sizes[4] = 18432
        late = self.trace + snapshot(1059, 18, 3)
        found = screen(late, sizes, 0)
        self.assertEqual(found["first_conflict"], {3: (1059, 18)})
        self.assertEqual(found["windows_clear"], [True])
        self.assertEqual(screen(late, sizes, 3)["first_conflict"], {})
        self.assertEqual(screen(self.trace+snapshot(852, 18, 3), sizes, 0)["windows_clear"], [False])

    def test_guard_exact_boundary_and_reject_moved_slots(self):
        trace = self.trace + snapshot(846, 6, 0)
        sizes = {4: 16384, 6: 43008}
        self.assertEqual(screen(trace, sizes, 0)["margins"][0], 0)
        sizes[6] += 4
        self.assertFalse(screen(trace, sizes, 0)["windows_clear"][0])
        with self.assertRaisesRegex(ValueError, "Moved"):
            screen(trace.replace(str(BASES[0]).encode(), b"0"), sizes, 0)
        with self.assertRaisesRegex(ValueError, "opening"):
            screen(snapshot(1, 6), sizes, 0)
        with self.assertRaisesRegex(ValueError, "Untested"):
            layout(6)
