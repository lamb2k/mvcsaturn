import unittest

from update_windows import describe, windows


def samples():
    return [dict(field=20+i, tick=t, middle=m, spriteHash=s)
            for i, (t, m, s) in enumerate([
                (1, None, 0), (1, True, 0), (2, False, 1), (2, False, 1),
                (3, True, 1), (3, True, 1), (4, False, 1), (4, True, 1),
                (5, False, 1), (5, False, 1)])]


class UpdateWindows(unittest.TestCase):
    def test_only_complete_windows(self):
        result = describe(iter(samples()))
        self.assertEqual(result["counts"], dict(bounded=3, eligible=3,
                         unchanged_middle=1, unchanged_middle_new_buffer=1))
        self.assertEqual(result["first_change_offsets"], {0: 1, 1: 1})
        self.assertEqual(result["longest_unchanged"]["first"], 22)
        self.assertEqual([w["middle_changes"] for w in windows(samples())], [0, 2, 1])
        self.assertEqual(list(windows(samples()[:4])), [])

    def test_missing_is_not_static(self):
        rows = samples()
        rows[3]["middle"] = None
        result = describe(rows)
        self.assertEqual(result["counts"], dict(bounded=3, eligible=2, missing_delta=1))
        self.assertIsNone(result["longest_unchanged"])

    def test_jump_excludes_both_neighbors(self):
        rows = samples()
        for row in rows[4:]:
            row["tick"] += 1
        self.assertEqual(describe(rows)["counts"], dict(bounded=3, multiple_steps=2, eligible=1))

    def test_invalid_rows(self):
        for key, value in (("tick", 1), ("field", 20), ("middle", 1),
                           ("spriteHash", -1), ("spriteHash", 2**64)):
            rows = samples()
            rows[5][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                describe(rows)
