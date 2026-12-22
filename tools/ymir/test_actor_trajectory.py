import unittest
from actor_trajectory import compare


def rows(states):
    return [" ".join(map(str, [n//2, 123, (65534+n)%65536, 1,
                               ((126+n)%128)<<8, 8 if n else 4, 8, 0, state]+[0]*35))
            for n, state in enumerate(states)]


class TrajectoryTest(unittest.TestCase):
    def test_shifted_hold_and_wrap(self):
        a = rows([0, 1, 1, 2, 3])
        b = rows([0, 1, 2, 2, 4])
        self.assertEqual(compare(a, b)["first_different_transitions"], {})

    def test_divergence(self):
        a = rows([0, 1, 1, 2, 3])
        b = rows([0, 1, 3, 2, 3])
        d = compare(a, b)["first_different_transitions"][0]
        self.assertEqual((d["index"], d["left"]["word"], d["right"]["word"]),
                         (1, "0x2", "0x3"))
        self.assertFalse(d["tail_only"])
        self.assertTrue(compare(a, rows([0, 1, 1, 1, 1]))
                        ["first_different_transitions"][0]["tail_only"])

    def test_reject(self):
        a = rows([0, 1, 2, 3])
        for b in (a[1:], a[:2]+a[3:], a[:2], a+["1"], a+a[-1:],
                  a[:2]+[a[2].replace(" 8 8 ", " 8 9 ")]+a[3:]):
            with self.assertRaises(ValueError):
                compare(a, b)
