import unittest
from flip_order import compare_runs


def states(values):
    return {g: ([v], [0], [1], 2) for g,v in enumerate(values, 10)}


class TestOrder(unittest.TestCase):
    def test_shift_not_skip(self):
        r = compare_runs(states("aaabc"), states("aabbc"))
        self.assertEqual(r["objects"]["first_shift"], [13, 12])
        self.assertTrue(r["objects"]["same_order"])

    def test_skip(self):
        r = compare_runs(states("aaabc"), states("aaacc"))
        self.assertEqual(r["objects"]["matched_runs"], 1)
        self.assertEqual(r["objects"]["first_mismatch"], [(13, ["b"]), (13, ["c"])])
        self.assertTrue(r["actors"]["same_order"])

    def test_tail(self):
        r = compare_runs(states("aabc"), states("aaa"))
        self.assertEqual(r["tails"], [1,0])
        self.assertFalse(r["objects"]["same_order"])
        self.assertIsNone(r["objects"]["first_mismatch"])

    def test_missing(self):
        broken = states("abc")
        del broken[11]
        with self.assertRaises(ValueError):
            compare_runs(broken, states("abc"))
