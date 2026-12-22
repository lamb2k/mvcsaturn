import unittest

from stable_pixels import compare


class StablePixels(unittest.TestCase):
    def test_unsynchronized_samples(self):
        a, b, dim, blank = (bytes([v, 0, 0]) for v in (33, 39, 1, 0))
        ref = [a + a + dim + blank + b + a, a + b + dim + blank + b + a]
        obs = [b + a + blank + b + blank + blank, a + b + blank + b + blank + dim]
        expected = dict(eligible=4, always_black=2, black_by_row={0: 1, 1: 1},
                        matching_high_bits=1, other=1)
        self.assertEqual(compare(ref, obs, 3, 2), expected)
        self.assertEqual(compare(reversed(ref), reversed(obs), 3, 2), expected)

    def test_no_reference_content(self):
        frames = [bytes(3), bytes(3)]
        self.assertEqual(compare(frames, frames, 1, 1)["eligible"], 0)

    def test_incomplete(self):
        frames = [bytes(3), bytes(3)]
        for bad in ([], frames[:1], frames + [bytes(4)], frames + [None]):
            with self.assertRaises(ValueError):
                compare(frames, bad, 1, 1)
        with self.assertRaises(ValueError):
            compare(frames, frames, True, 1)
