import unittest

from picture_returns import held_returns


class Returns(unittest.TestCase):
    def test_alternation_uses_last_prior_tick(self):
        rows = [(11+i, t, h, 7) for i, (t, h) in enumerate(
            [(0, 1), (5, 1), (5, 2), (5, 2), (5, 1), (6, 2)])]
        self.assertEqual(held_returns(rows), [
            dict(start=13, stop=15, fields=2, ticks=0, screen_changed=True, sprite_changed=False),
            dict(start=15, stop=16, fields=1, ticks=1, screen_changed=True, sprite_changed=False)])

    def test_joint_return_requires_both_hashes(self):
        rows = [(0, 2, 1, 3), (1, 2, 2, 4), (2, 2, 1, 5)]
        self.assertEqual(held_returns(rows), [])
        rows[-1] = (2, 2, 1, 3)
        self.assertTrue(held_returns(rows)[0]["sprite_changed"])

    def test_invalid_tail(self):
        for tail in [(4, 1, 2, 3), (2, 0, 2, 3), (2, 1, 0, 2**64)]:
            with self.assertRaises(ValueError):
                held_returns([(1, 1, 2, 3), tail])
