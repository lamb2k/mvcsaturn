import unittest

from music_progress import ROW, progress


def sample(field, cursor, written, **changes):
    data = [field, 737, cursor, 0, 5944, 1486, 14, 0x68000, 0, 61440,
            1, 1, 0, written, written, 16000, 2, 46, 55]
    for index, value in changes.items():
        data[int(index)] = value
    return ROW.pack(*data)


class MusicProgressTests(unittest.TestCase):
    def test_wrap_during_flat_producer(self):
        blob = (sample(3, 61300, 61440) + sample(4, 127, 61440)
                + sample(5, 395, 61440) + sample(6, 662, 63488))
        self.assertEqual(progress(blob, 3, 7, 46),
                         dict(intervals=3, advanced=802, wraps=1,
                              produced=2048, changes=1, longest_flat=2))

    def test_reject_change_of_track_reset_or_corruption(self):
        first = sample(3, 61300, 61440)
        for col, bad in [(0, 3), (1, 735), (2, 1280), (4, 0), (5, 1485),
                         (7, 0), (9, 65536), (10, 0), (13, 0), (14, 0),
                         (15, 0), (16, 0), (17, 45), (18, 54)]:
            with self.subTest(col=col), self.assertRaises(ValueError):
                progress(first+sample(4, 127, 61440, **{str(col): bad}), 3, 5, 46)
        with self.assertRaises(ValueError):
            progress(first, 3, 5, 46)
