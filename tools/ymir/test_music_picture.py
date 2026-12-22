import struct
import unittest

from music_picture import compare


class MusicPictureTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(field=i, callbacks=i, tick=t, pixels=p, playfield=p,
                          spriteHash=1, pcm_frames=2*i)
                     for i, (t, p) in enumerate([(0, 1), (1, 2), (1, 3),
                                                 (1, 3), (1, 3), (2, 3), (2, 3)], 1)]
        self.pins = [(r["field"], r["pcm_frames"]) for r in self.rows]
        self.data = b"".join(struct.pack("<HH", i*5944//16384, 256*int(i in (1, 4, 6, 9, 10, 13)))
                             for i in range(14))

    def test_boundary_and_preroll(self):
        result = compare(self.data, bytes(8), self.rows, self.pins, first=0, minimum=2)
        self.assertEqual(result["from_key_on"]["mismatches"], 6)
        counts = result["active"]
        self.assertEqual(counts["long_hold"], dict(intervals=2, pairs=4, mismatches=2, previous_lap=0))
        for name in ("tick", "picture_only", "short_hold"):
            self.assertEqual(counts[name]["mismatches"], 1)
        self.assertEqual(sum(v["pairs"] for v in counts.values()), 12)

    def test_missing_evidence(self):
        for pins in (self.pins[:-1], self.pins[::-1]):
            with self.assertRaises(ValueError):
                compare(self.data, bytes(8), self.rows, pins, first=0)
        with self.assertRaises(ValueError):
            compare(self.data[:-4], bytes(8), self.rows, self.pins, first=0)
        del self.rows[1]["playfield"]
        with self.assertRaises(ValueError):
            compare(self.data, bytes(8), self.rows, self.pins, first=0)
