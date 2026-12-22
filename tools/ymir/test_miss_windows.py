import unittest

from miss_windows import windows


class MissWindows(unittest.TestCase):
    def test_grouped_and_consecutive(self):
        rows = [(10, 51, None), (11, 52, 0), (12, 55, 4), (13, 60, 1)]
        self.assertEqual(windows(rows), [
            dict(first=10, last=12, events=[(11, 1), (12, 3)], misses=4, reason="change"),
            dict(first=12, last=13, events=[(13, 5)], misses=5, reason="change")])

    def test_missing_comparison_splits_both_ways(self):
        rows = [(0, 1, 0), (1, 2, 0), (2, 4, None), (3, 5, 1), (4, 6, 0)]
        self.assertEqual([(r["last"], r["reason"], r["misses"]) for r in windows(rows)],
                         [(1, "boundary", 1), (2, "unknown_delta", 2),
                          (3, "change", 1), (4, "end", 1)])

    def test_independent_deadlines(self):
        rows = [(0, 0, None), (1, 1, 0), (2, 3, 0), (3, 3, 0), (4, 3, 10)]
        self.assertEqual([r["reason"] for r in windows(rows, horizon=2)], ["limit", "change"])
        self.assertEqual([r["last"] for r in windows(rows, horizon=0)], [1, 2])
        self.assertEqual(windows(rows, horizon=3)[0]["misses"], 3)

    def test_invalid(self):
        for tail in [(0, 3, 0), (2, 3, 0), (1, 1, 0), (1, 3, -1)]:
            with self.assertRaises(ValueError):
                windows([(0, 2, 0), tail])
        with self.assertRaises(ValueError):
            windows([])
