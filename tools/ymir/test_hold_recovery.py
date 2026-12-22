import unittest

from hold_recovery import Sample, recoveries, recovery_windows


class TestRecovery(unittest.TestCase):
    def test_disjoint_intervals(self):
        rows = [Sample(i, i // 10, i in (1, 4, 7, 14, 25), None) for i in range(27)]
        self.assertEqual(recovery_windows(iter(rows), 2), [(4, 10), (14, 20)])
        rows[6] = Sample(6, 0, None, None)
        self.assertEqual(recovery_windows(rows, 2), [(4, 10), (14, 20)])

    def test_exclude_opening_and_immediate_advance(self):
        rows = [Sample(i, int(i >= 7), i == 3, None) for i in range(9)]
        self.assertEqual(recovery_windows(rows, 2), [])

    def test_two_holds_one_tick(self):
        rows = [Sample(i, int(i == 8), i in (1, 4), (int(i >= 4),)) for i in range(9)]
        a, b = recoveries(rows, 2)
        self.assertEqual((a["first"], a["last"], a["exit"], a["request"]), (1, 3, 4, "new"))
        self.assertEqual((b["first"], b["last"], b["exit"], b["request"]), (4, 7, 8, "same"))
        self.assertFalse(a["left_clipped"])
        self.assertEqual((a["tick"], b["tick"]), (8, 8))

    def test_unknown_break_and_right_clip(self):
        rows = [Sample(i, 1, None if i == 4 else False, None) for i in range(8)]
        self.assertEqual(recoveries(rows, 4), [])
        for hold in recoveries(rows, 3):
            self.assertTrue(hold["left_clipped"])
            self.assertIsNone(hold["exit"])
            self.assertIsNone(hold["tick"])

    def test_picture_without_observed_tick(self):
        a, = recoveries([Sample(i, 2, i == 9, None) for i in range(10)])
        self.assertEqual(a["request"], "clear")
        self.assertTrue(a["picture"])
        self.assertIsNone(a["tick"])

    def test_bad_samples(self):
        for bad in (Sample(2, 0, False, None), Sample(1, 0, False, None),
                    Sample(1, 1, 0, None), Sample(1, 1, False, ())):
            with self.assertRaises(ValueError):
                recoveries([Sample(0, 1, None, None), bad])
