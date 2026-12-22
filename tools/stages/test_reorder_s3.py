import struct
import unittest
from reorder_s3 import swap_runs


class Reorder(unittest.TestCase):
    pool = b"".join(bytes([i])*128 for i in range(6))
    table = struct.pack(">10H", 3, 0, 1, 0x4002, 0x8004, 9, 0xc005, 3, 1, 0xffff)

    def test_round_trip(self):
        t, p = swap_runs(self.table, self.pool, 4, 1, 2)
        self.assertEqual(p[::128], bytes([0, 4, 5, 3, 1, 2]))
        self.assertEqual(struct.unpack(">10H", t), (3, 0, 4, 0x4005, 0x8001, 9, 0xc002, 3, 4, 0xffff))
        self.assertEqual(swap_runs(t, p, 1, 4, 2), (self.table, self.pool))

    def test_ranges(self):
        for args in [(0, 1, 1), (1, 2, 2), (1, 5, 2), (2, 3, 0)]:
            with self.assertRaises(ValueError):
                swap_runs(self.table, self.pool, *args)

    def test_malformed(self):
        for table in [self.table[:-1], self.table*2, struct.pack(">5H", 1, 6, 0, 0, 0)]:
            with self.assertRaises(ValueError):
                swap_runs(table, self.pool, 1, 2, 1)
        with self.assertRaisesRegex(ValueError, "missing quadrant"):
            swap_runs(struct.pack(">5H", 1, 0xc001, 0, 0, 0), bytes(16384*128), 1, 16383, 1)
