import unittest
from granule_plan import inventory, plan


class GranulePlanTest(unittest.TestCase):
    def test_whole_runs_only(self):
        owners, removed = inventory([[1, 2, 3, 5, 6], [6]], [1, 2, 5, 6, 10])
        self.assertEqual(removed, [(1, 2)])
        self.assertEqual(owners[6], 1)
        self.assertEqual(inventory([[1, 2]], [1, 2, 3])[1], [])

    def test_full_span_and_repeats(self):
        old = [[1, 2]]
        asks = [(8*64+63, 2, 4), (8*64+63, 2, 3), (20*64, 1, 7)]
        self.assertEqual(plan(old, [1, 2, 5], asks, 1), [5, 8, 9])
        self.assertEqual(plan(old, [1, 2, 5], reversed(asks), 1), [5, 8, 9])

    def test_page_limit_and_earlier_boundary(self):
        requests = [(65*64, 1, 20), (2*64-1, 2, 15), (5*64, 4, 0)]
        self.assertEqual(plan([[1]], [1, 10], requests, 1), [5, 10])
        self.assertEqual(plan([[1]], [1, 10], requests, 2), [10, 65])

    def test_reject_invalid_input(self):
        for keys in ([], [2, 2], [3, 2], [-1], [65536]):
            with self.assertRaises(ValueError):
                inventory([], keys)
        with self.assertRaises(ValueError):
            plan([[1]], [1, 66], [], 1)
        with self.assertRaises(ValueError):
            plan([[1, 2]], [1, 2], [(0, 1, 1)], 1)
        with self.assertRaises(ValueError):
            plan([[1]], [1], [(4194303, 2, 3)], 1)
