import struct
import unittest

from slave_profile import intervals, histogram, by_symbol


def packed(*rows):
    return b"".join(struct.pack("<III", *row) for row in rows)


class SlaveProfile(unittest.TestCase):
    def test_noncontiguous_selection(self):
        profile = intervals(packed((9, 10, 3729), (10, 12, 3729),
                                   (11, 10, 100), (11, 14, 3629)))
        counts = histogram(profile, [9, 11])
        self.assertEqual(counts, {10: 3829, 14: 3629})
        symbols = ["08 T draw", "0e d data", "12 t end"]
        self.assertEqual(by_symbol(counts, symbols), {"draw": 3829, "unknown": 3629})
        for selection in [[], [8], [10, 9], [11, 11]]:
            with self.assertRaises(ValueError):
                histogram(profile, selection)

    def test_loader_gap(self):
        self.assertEqual(by_symbol({0x0600b5d0: 17}, ["024d2cf4 T cart", "06014000 T start"]),
                         {"unknown": 17})

    def test_bad_capture(self):
        a = packed((1, 4, 3729))
        for data in [b"", a[:-1], a+a, packed((1, 1, 3729)), a+packed((3, 4, 3729)),
                     packed((1, 2, 2000)), a+packed((1, 8, 0))]:
            with self.assertRaises(ValueError):
                intervals(data)

