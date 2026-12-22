import struct
import unittest

from scroll_source import compare


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.vram = bytearray(0x30000)
        # Start at tile 63,63, crossing both axes and the 8-row boundary.
        self.head = "20 18 7 9080 90c0 92c0 790 7d0 " + "0 " * 14
        self.cells = ["0"] * 117
        for i, index in ((0, 4095), (1, 3591), (13, 504), (14, 0), (105, 7)):
            struct.pack_into(">I", self.vram, 0x2c000 + 4 * index, 0x14c20000 + i)
            self.cells[i] = format(0x14c20000 + i, "x")

    def test_wrap_and_attribute(self):
        row = self.head + " ".join(self.cells)
        self.assertEqual(compare([row], self.vram, 0x92c0), [(20, 18, 7, [])])
        self.cells[14] = "14c2000f"
        bad = compare([self.head + " ".join(self.cells)], self.vram, 0x92c0)
        self.assertEqual(bad[0][3], [(0, 0, 0x14c2000e, 0x14c2000f)])

    def test_missing_or_corrupt_capture(self):
        row = self.head + " ".join(self.cells)
        for lines in ([], [row, row], [self.head], [row + " 0"]):
            with self.assertRaises(ValueError):
                compare(lines, self.vram, 0x92c0)
        with self.assertRaises(ValueError):
            compare([row], self.vram, 0x92c0, origin=(0, 0))
        with self.assertRaises(ValueError):
            compare([row], self.vram, 0x9280)
        with self.assertRaises(ValueError):
            compare([row], self.vram[:-1], 0x92c0)
