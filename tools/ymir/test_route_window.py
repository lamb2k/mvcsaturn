import unittest

from route_window import window


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(field=10+i, callbacks=20+i, tick=i*2, spriteHash=i//2,
                          pixels=i, playfield=0, tiles=i, scroll_missing=0,
                          pcm_frames=i*737) for i in range(4)]
        self.starts = [dict(field=i+10, sample=i*737, start=2, due=1,
                            misses=[1], clip=7) for i in range(3)]

    def test_shared_cut(self):
        errors = [736, 737, 1474]
        r = window(self.rows, errors, self.starts, 11, 12)
        self.assertEqual(r, dict(ticks=2, changes=dict(spriteHash=1, pixels=1, playfield=0),
                                 misses=[(12, "tiles", 1)], late=[(11, 7, 1)],
                                 pairs=737, music_errors=1))

    def test_reject_bad_alignment(self):
        for errors in ([737, 737], [1474, 737], [2211]):
            with self.assertRaises(ValueError):
                window(self.rows, errors, self.starts, 10, 13)
        for key, value in (("sample", 1475), ("due", 3), ("field", 13)):
            with self.assertRaises(ValueError):
                window(self.rows, [], [dict(self.starts[1], **{key:value})], 10, 13)
        for key, value in (("pcm_frames", 0), ("tiles", 0), ("field", 14)):
            with self.assertRaises(ValueError):
                window(self.rows[:2]+[dict(self.rows[2], **{key:value})]+self.rows[3:],
                       [], [], 10, 13)
