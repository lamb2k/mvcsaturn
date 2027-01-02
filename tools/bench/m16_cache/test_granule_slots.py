import unittest

from granule_slots import activations, choose, opening


class SlotsTest(unittest.TestCase):
    def test_exact_page_registration_and_slots(self):
        early = [[2, 3, 4, 5, 6, 7]]
        stage = [2, 3, 68, 130]
        asks = [[(61*64+62, 4, 19), (69*64, 1, 500), (66*64, 1, 500)]]
        result = choose(early, stage, asks, {61}, set())
        self.assertEqual(result, [61, 62, 68, 130])
        self.assertEqual(activations(early, result), [(2, 1), (3, 2)])

    def test_scattered_holes(self):
        early = [[2, 9, 13]]
        stage = [2, 6, 9, 11]
        # Never break a chain across two one-slot holes.
        asks = [[(61*64+62, 4, 100), (45*64, 1, 9), (42*64, 1, 1)]]
        self.assertEqual(choose(early, stage, asks, {61}, set()), [45, 6, 42, 11])
        with self.assertRaises(ValueError):
            choose(early, stage, asks, {61}, {45})

    def test_order_independence_and_equal_history_weight(self):
        early = [[2]]
        stage = [2, 9]
        left = [(11*64, 1, 1)]*8
        right = [(15*64, 1, 2)]
        for inputs in ([left, right], [right, left]):
            self.assertEqual(choose(early, stage, inputs, set(), set()), [15, 9])
            self.assertEqual(choose(early, stage, inputs, set(), {15}), [11, 9])

    def test_protect_opening_and_entire_chain(self):
        protected = opening(b"1 161 key 639 4 333\n3 162 key 705 1 343\n")
        self.assertEqual(protected, {9, 10})
        calls = [[(11*64, 1, 99), (21*64, 1, 3), (23*64, 1, 2)]]
        self.assertEqual(choose([[2, 3]], [2, 3], calls, {10}, protected), [21, 23])
        with self.assertRaises(ValueError):
            opening(b"1 0 key 25 2 0")
        with self.assertRaises(ValueError):
            opening(b"1 3 key 4194303 2 0")

    def test_invalid_call_or_insufficient_space(self):
        for history in ([], [(62, 4, 10)], [(1, 65, 10)], [(128, 1, 0)]):
            with self.assertRaises(ValueError):
                choose([[2]], [2], [history], set(), set())
