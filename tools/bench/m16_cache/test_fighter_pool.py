import struct
import unittest

from fighter_pool import samples, sizes


class PoolTest(unittest.TestCase):
    def setUp(self):
        self.blob = bytearray(4096)
        self.blob[:4] = b"MVT6"
        struct.pack_into(">5I", self.blob, 8, 2, 3, 96, 96, 120)
        struct.pack_into(">II", self.blob, 36, 128, 256)
        struct.pack_into(">6I", self.blob, 96, 100, 2, 0, 200, 1, 2)
        self.blob[120:123] = bytes([4, 1, 5])

    def test_distinct_indices(self):
        self.assertEqual(sizes(self.blob), {100: 4, 101: 1, 200: 5})
        for offset, value in ((108, 101), (116, 1), (36, 119), (40, 4097), (8, 500)):
            bad = self.blob.copy()
            struct.pack_into(">I", bad, offset, value)
            with self.assertRaises(ValueError):
                sizes(bad)

    def test_sample_window(self):
        data = bytearray(5352)
        struct.pack_into(">I", data, 0, 50)
        struct.pack_into(">I", data, 2676, 51)
        data[1968] = 9
        values, = samples(data, 50, 51)
        self.assertEqual(len(values), 691)
        self.assertEqual(values[0], 9)
        with self.assertRaises(ValueError):
            samples(data[:-1], 50, 51)
        with self.assertRaises(ValueError):
            samples(data, 52, 60)
