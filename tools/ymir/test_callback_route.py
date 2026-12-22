from hashlib import sha256
import unittest

from callback_route import route


class CallbackRoute(unittest.TestCase):
    def test_matches_both_mame_repetitions(self):
        # MVC1992. The four controller files match both closed captures.
        for player, positive, negative in [
            (1, "2716acac301daad2ecb82ea52d17ea6011020adda2b1d77b4d89c6353657c857",
             "2dbe9171629c1d9d3cf610b46a64a382436cfa904b2b2c9f1d60e5de760158a2"),
            (2, "9ecdf23e894473cc86bebceb73abf91fed78a8a48fa1eef488e1c630d975708a",
             "cd9016c802d22198ad3c72d9bbc9c851686d9bde7b2d98f1c99bbcfab5b3d9ea"),
        ]:
            full = route(player)
            control = route(player, without_hk=True)
            self.assertEqual(sha256(full).hexdigest(), positive)
            self.assertEqual(sha256(control).hexdigest(), negative)
            changes = []
            for a, b in zip(full.splitlines(), control.splitlines(), strict=True):
                if a != b:
                    when, x = map(int, a.split())
                    other, y = map(int, b.split())
                    self.assertEqual(when, other)
                    self.assertEqual(x ^ y, 1 << (13 if player == 1 else 23))
                    changes.append(when)
            self.assertEqual(changes, [3299 + 29 * i + offset
                                       for i in range(22) for offset in (0, 2)])

    def test_requires_one_side(self):
        for invalid in (0, 3, None):
            with self.assertRaises(ValueError):
                route(invalid)
