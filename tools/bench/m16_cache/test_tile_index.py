import struct
import unittest

from tile_index import BASE, CAPACITY, replay, trial


def packed(*words):
    return struct.pack("<%dI" % len(words), *words)


END = 0xffffffff
INIT = (0xf1000000, BASE, CAPACITY)


def fill(key, slot):
    return key, 0xf6000000, key, 0xf5000000, BASE + 128 * slot


class TestTileIndex(unittest.TestCase):
    def test_merged_heads(self):
        raw = packed(*INIT, *fill(1, 0), *fill(4101, 1), 0xf8000000, 1, 0, END)
        self.assertEqual(replay(raw, 1, 2), dict(
            inline_hits=1, find_calls=2, uploads=2, added_find_calls=1,
            probes_8192=1, probes_4096=4, unlink_8192=0, unlink_4096=0))

    def test_reuse_and_warmup(self):
        raw = packed(*fill(1, 0), *fill(4101, 1), END, 0xf7000000, *fill(2, 0),
                     0xf0000000, 1, 255, 0xf8000000, 4101, 1, END)
        result = replay(raw, 2, 3)
        self.assertEqual((result["unlink_8192"], result["unlink_4096"]), (1, 2))
        self.assertEqual((result["find_calls"], result["uploads"]), (2, 1))
        self.assertEqual(result["added_find_calls"], 0)

    def test_reinit(self):
        raw = packed(*fill(1, 0), *INIT, *fill(1, 0), END)
        self.assertEqual(replay(raw, 1, 2)["unlink_4096"], 0)

    def test_invalid(self):
        for stream in (b"", b"x", packed(1), packed(END), packed(0xff000000, END),
                       packed(0xf8000000, 1), packed(1, 0xf6000000, 2, END),
                       packed(0xf5000000, BASE, END), packed(0xf1000000, BASE, 1, END),
                       packed(*fill(1, CAPACITY), END),
                       packed(*fill(1, 0), *fill(8201, 1), 0xf8000000, 1, 0, END)):
            with self.subTest(stream=stream), self.assertRaises(ValueError):
                replay(stream, 1, 2)

    def test_unknown_link(self):
        with self.assertRaises(ValueError):
            trial({".lw": (0x259000, bytes(239576))}, [])
