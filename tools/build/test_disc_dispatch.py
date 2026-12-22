"""Synthetic controls for the packed dispatch table verifier."""
from pathlib import Path
import struct
import unittest

from check_disc_dispatch import check, pinned


class DiscDispatchTest(unittest.TestCase):
    symbols = """00000100 T _mvc_dtab_n
00000104 T _mvc_dtab_f
00000110 T _mvc_dtab_lo
00000116 T _mvc_dtab_blk
00000200 T _f_1
00000202 T _f_3
00000204 T _f_10002
"""
    data = struct.pack(">4I3H65H", 3, 512, 514, 516, 1, 3, 2, 0, 2, *([3]*63))

    def test_valid(self):
        self.assertEqual(check(self.data, self.symbols, [1, 0x10002]), 3)

    def test_bad_table(self):
        for blob in (self.data*2, self.data[:-1], self.data[:7]+b"\x04"+self.data[8:],
                     self.data[:16]+b"\x00\x03\x00\x01"+self.data[20:]):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                check(blob, self.symbols)

    def test_missing_target(self):
        with self.assertRaisesRegex(ValueError, "missing required"):
            check(self.data, self.symbols, [2])

    def test_exclude_stubs_and_aliases(self):
        extra = self.symbols + "00000208 T _f_7\n00000200 T _f_9\n"
        self.assertEqual(check(self.data, extra, forbidden=[7]), 3)
        for bad in (1, 9):
            with self.assertRaisesRegex(ValueError, "stub destination"):
                check(self.data, extra, forbidden=[bad])
        with self.assertRaisesRegex(ValueError, "missing forbidden"):
            check(self.data, extra, forbidden=[11])

    def test_fetch_maps(self):
        from check_disc_dispatch import check_fetch_maps
        lo, hi = bytearray(131072), bytearray(131072)
        lo[0] = 128
        hi[4096] = 2

        def run(captures, native=(14,)):
            return check_fetch_maps(self.data, self.symbols, [14, 0x10002, 16],
                                    native, [], captures)

        self.assertEqual(run([lo, hi]), dict(captures=2, mapped=2,
                         required=1, native=1, destinations=3))
        with self.assertRaisesRegex(ValueError, "missing required"):
            run([lo, hi], [])
        for bad in ([], [hi[:-1]], [bytes(131072)], [lo]):
            with self.assertRaises(ValueError):
                run(bad)

    def test_wrong_hash(self):
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            pinned(Path(__file__), "0"*64)


if __name__ == "__main__":
    unittest.main()
