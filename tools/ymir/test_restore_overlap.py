import unittest

from restore_overlap import compare


class RestoreOverlap(unittest.TestCase):
    rows = [(6, 9, 11), (7, 10, 11), (11, 13, 20)]

    def check(self, *arms, closed=False):
        return compare([6, 7, 11], *arms, width=3, closed=closed)

    def test_live_before_restore(self):
        result = self.check(self.rows, self.rows[:2], [])
        self.assertEqual((result["continuous_overlap"], result["restored_overlap"]), (2, 0))
        with self.assertRaisesRegex(ValueError, "field 7 column 2"):
            self.check([], self.rows, [self.rows[0], (7, 10, 12)])

    def test_closed_requires_all_rows(self):
        self.assertEqual(self.check(*[self.rows]*3, closed=True)["restored_overlap"], 3)
        for arm in (self.rows[:-1], self.rows[1:], self.rows*2, [(6, True, 11)], [(6, 9)]):
            with self.subTest(arm=arm), self.assertRaises(ValueError):
                self.check(self.rows, self.rows, arm, closed=True)

    def test_bad_schedule(self):
        for fields in ([], [6, 6], [7, 6]):
            with self.assertRaises(ValueError):
                compare(fields, [], [], [], width=3)
