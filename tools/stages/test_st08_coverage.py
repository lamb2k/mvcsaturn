import unittest

from st08_coverage import PIECES, check_layout, extend


class Stage8Test(unittest.TestCase):
    def setUp(self):
        self.data = [bytearray(sum(n for _, n in layer)) for layer in PIECES]
        self.data[1][128:256] = self.data[2][256:384] = bytes(range(128))

    def test_shared_patterns_count_once(self):
        self.assertEqual(sum(map(len, self.data)), 0x67F00)
        self.assertEqual(check_layout(self.data), 0x7FE00)

    def test_conflicting_upload(self):
        self.data[2][383] ^= 1
        with self.assertRaisesRegex(ValueError, "conflicting upload"):
            check_layout(self.data)

    def test_back_screen_and_maps_protected(self):
        for base in (0x7F000, 0x17FE0, 0x1FFE0):
            with self.subTest(base=base), self.assertRaisesRegex(ValueError, "VRAM range"):
                check_layout(self.data, (((base, 0x5180),), *PIECES[1:]))

    def test_truncated(self):
        self.data[2].pop()
        with self.assertRaises(ValueError):
            check_layout(self.data)

    def test_blank(self):
        self.data[1][0] = 1
        with self.assertRaisesRegex(ValueError, "blank"):
            check_layout(self.data)

    def test_wrong_stage(self):
        with self.assertRaisesRegex(ValueError, "unknown ST08"):
            extend(bytes(1024), None)
