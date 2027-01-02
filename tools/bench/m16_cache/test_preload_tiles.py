import struct
import unittest

from preload_tiles import tiles
from tile_index import BASE

END, FETCH, PUT = 0xffffffff, 0xf6000000, 0xf5000000


def fixture(words, counters=((0, 2), (1, 0), (0, 1))):
    def fields(rows):
        return b"".join(struct.pack("<32I", i, *([0]*4), i-1, *([0]*21), p, f, 0, 0, 0)
                        for i, (p, f) in enumerate(rows, 1)).replace(b"\n", b"\r\n")
    return {"slots.bin": struct.pack("<%dI" % len(words), *words),
            "picture.bin": fields([(0, 0)]*3), "scope.bin": fields(counters)}


class TileWindowTest(unittest.TestCase):
    def test_boundaries_and_delayed_write(self):
        d = fixture([10, FETCH, 10, 11, FETCH, 11, END, PUT, BASE, END, 13, FETCH, 13, END])
        metrics, prefix, missed, uploaded = tiles(d.__getitem__, 1, 2, 3)
        self.assertEqual(missed, {10: 1})
        self.assertEqual(uploaded, {11: 1})
        self.assertEqual(metrics, dict(fetches_without_upload=1, uploads=1, missing_delta=2,
                                       misses_after_opening=0))
        self.assertEqual(len(prefix), 4)

    def test_truncated_or_inconsistent_events(self):
        for words in ([10, FETCH, 10, END, END], [10, FETCH, 11, END, END, END],
                      [10, FETCH, 10, END, PUT, BASE + 1, END, END],
                      [PUT, BASE, END, END, END], [1, END, END, END]):
            with self.subTest(words=words), self.assertRaises(ValueError):
                tiles(fixture(words).__getitem__, 1, 2, 3)

    def test_fetch_in_last_field_of_window(self):
        d = fixture([10, END, 13, FETCH, 13, END, PUT, BASE, END],
                    [(0, 0), (0, 1), (1, 0)])
        _, _, missed, uploaded = tiles(d.__getitem__, 1, 2, 3)
        self.assertFalse(missed)
        self.assertEqual(uploaded, {13: 1})

    def test_miss_belongs_to_fetch_field_not_next_lookup(self):
        d = fixture([10, FETCH, 10, END, 13, FETCH, 13, END, 14, END],
                    [(0, 1), (0, 1), (0, 0)])
        metrics, _, missed, _ = tiles(d.__getitem__, 1, 2, 3)
        self.assertEqual(missed, {10: 1, 13: 1})
        self.assertEqual(metrics["misses_after_opening"], 1)
