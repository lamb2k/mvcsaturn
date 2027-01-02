import unittest

from update_windows import compare_windows, detail, windows


class UpdateWindowTest(unittest.TestCase):
    def test_detail_keeps_carry_in_and_excludes_stop(self):
        carry = (8, 11, "first_data", (200, 1))
        result = detail(([2*i for i in range(10)], [], [9, 10, 14, 16],
                         [carry, (16, 18, "first_program", (202, 2))]), 5, 8)
        self.assertEqual(result, dict(fields=[10, 16], elapsed=6,
                                      changes=[10, 14], commands=[carry]))

    def test_same_field_updates_and_drive_boundaries(self):
        fields = [10, 11, 11, 13, 17, 24, 24, 26, 50]
        # Keep the last update on each field. A drive command touching a
        # boundary from the outside uses none of the interval.
        pic = [11, 17, 24, 30, 39, 49]
        spans, empty = windows(fields, pic, [(2, 11), (30, 31)], 0)
        self.assertEqual((spans, empty), ([(2, 4), (4, 6), (6, 7)], 0))
        self.assertEqual(windows(fields, pic, [(16, 18)], 0), ([(6, 7)], 1))

    def test_equal_gameplay_required_and_drive_evaluated_in_both(self):
        rows = [[0]*18 for _ in range(1520)]
        a = list(range(1520))
        b = [0]+[1+i//2 for i in range(1, 1520)]
        ref = (a, rows, [1501, 1507, 1514], [])
        trial = (b, rows, [], [(752, 753)])
        result = compare_windows(ref, trial)
        self.assertEqual(result["ranges"], [[1501, 1507, 6, 3, "drive"],
                                             [1507, 1514, 7, 4, "clear"]])
        self.assertEqual(result["totals"]["clear_shorter"], 1)
        changed = [row.copy() for row in rows]
        changed[-1][14] = 1
        with self.assertRaises(ValueError):
            compare_windows(ref, (b, changed, [], []))
