"""Host checks for the fixed memory budget in program_slots.py."""
import unittest

import program_slots as slots


class TestProgramSlots(unittest.TestCase):
    def setUp(self):
        self.bases = (0x22C1E0, 0x2391E0, 0x243CF0, 0x24E8E0) + tuple(
            slots.CART + 16384 * i for i in range(7)) + (slots.END - 8192,)
        self.sizes = slots.LIMITS[:10] + (24576, 8192)
        self.kinds = [1] * 240
        self.units = [1024] * 240
        self.lengths = [16384] * 240
        self.kinds[0], self.units[0], self.lengths[0] = 0, 3328, 53248
        self.units[233], self.lengths[233] = 1300, 20340

    def check(self):
        slots.validate(self.bases, self.sizes, self.kinds, self.units, self.lengths)

    def test_exact_fit(self):
        self.assertEqual(sum(self.sizes[4:]), 128 * 1024)
        self.check()

    def test_layout(self):
        self.bases = self.bases[:-1] + (self.bases[-1] - 4096,)
        with self.assertRaisesRegex(ValueError, "noncontiguous"):
            self.check()
        self.bases = self.bases[:-1] + (slots.END - 8192,)
        self.sizes = self.sizes[:-1] + (12288,)
        with self.assertRaisesRegex(ValueError, "area changed"):
            self.check()

    def test_capacity(self):
        self.units[1] = 1025
        with self.assertRaisesRegex(ValueError, "Too few regular"):
            self.check()
        self.units[1] = 1537
        with self.assertRaisesRegex(ValueError, "No slot"):
            self.check()

    def test_group_metadata(self):
        for value in (20336, 20341, 20804):
            self.lengths[233] = value
            with self.assertRaises(ValueError):
                self.check()
        self.lengths[233] = 20340
        self.kinds[233] = 0
        with self.assertRaisesRegex(ValueError, "Unexpected group"):
            self.check()
        self.lengths.pop()
        with self.assertRaisesRegex(ValueError, "table length"):
            self.check()

    def test_wrong_link(self):
        with self.assertRaisesRegex(ValueError, "symbol"):
            slots.trial({}, {}, self.lengths)
        sections = {".hw": (0x06014000, b""), ".cart0": (0x02460000, b"")}
        with self.assertRaisesRegex(ValueError, "runtime"):
            slots.trial(sections, slots.PLACEMENT, self.lengths)


if __name__ == "__main__":
    unittest.main()
