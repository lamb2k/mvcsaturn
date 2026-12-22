import struct
import unittest

from owner_lifetime import occupancy, stable_window


class Lifetime(unittest.TestCase):
    def test_unchanged_count_can_hide_rotation(self):
        rows = [(1, 0, 0), (2, 0, 0), (0, 1, 0), (3, 0, 0), (0, 2, 0)]
        data = b"".join(struct.pack(">III3B", f, 3, 42, *r)
                        for f, r in enumerate(rows, 15))
        result = occupancy(data, (99, 41, 50), 42, 15, 20)
        self.assertEqual(result["distinct"], 2)
        self.assertEqual(result["first_reclaim"], {99: (17, 18), 41: (18, 19)})
        self.assertEqual(result["boundaries"]["changes"], 4)
        spans = result["spans"]
        self.assertEqual(len(spans), 4)
        for i in range(15, 20):
            for j in range(i+1, 21):
                expected = {p for k, p in enumerate((99, 41, 50))
                            if all(not r[k] for r in rows[i-15:j-15])}
                self.assertEqual(stable_window(spans, i, j), expected)
        for bad in (spans[1:], spans[:-1], spans[:1]+spans[2:], spans[:1]+spans):
            with self.assertRaises(ValueError):
                stable_window(bad, 15, 20)

    def test_constant_map_and_missing_sample(self):
        row = struct.pack(">III2B", 1, 2, 9, 1, 0)
        result = occupancy(row, (1, 2), 9, 1, 2)
        self.assertEqual(result["spans"], [(1, 2, 1 << 2)])
        self.assertFalse(result["first_reclaim"])
        with self.assertRaises(ValueError):
            occupancy(row, (1, 2), 9, 1, 3)

    def test_empty_then_highest_physical_page(self):
        raw = b"".join(struct.pack(">III2B", i, 2, 9, 1, owner)
                       for i, owner in enumerate((1, 0, 1)))
        result = occupancy(raw, (0, 1023), 9, 0, 3)
        self.assertEqual(result["first_reclaim"], {1023: (1, 2)})
        self.assertEqual(stable_window(result["spans"], 1, 2), {1023})
        self.assertFalse(stable_window(result["spans"], 0, 3))
        with self.assertRaises(ValueError):
            stable_window([(0, 1, -1)], 0, 1)
