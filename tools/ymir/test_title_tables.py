import unittest

from title_tables import SITES, title_tables


def sample():
    rows = []
    for i, stage in enumerate((256, 256, 257)):
        for j, (pc, op) in enumerate(SITES):
            rows.append([3000+i, pc, op, 0x60e7844,
                         0x25c00060 + (i % 2) * 32768 + 870 * 32,
                         0x25c00000, 0x25d00000, 0, 32768, i % 2,
                         1, 1, 0, 1, 0, stage, 1] + ([255, 0, 94] * 32 if j == 1 else []))
    return rows


def check(rows):
    return title_tables(" ".join(map(str, row)) for row in rows)


class TitleTables(unittest.TestCase):
    def test_exact_fit(self):
        result = check(sample())
        self.assertEqual(result["spare"], 0)
        self.assertEqual(result["banks"], [0, 94])
        self.assertEqual(result["per_table"], {0: 1, 1: 1})

    def test_reject_bad_targets(self):
        for row, col, delta in [(1, 4, 32), (4, 4, 1), (1, -1, 1), (1, 9, 1),
                                (5, 9, -1), (4, 2, 4), (3, 8, 32), (6, 0, -2)]:
            with self.subTest(row=row, col=col):
                rows = sample()
                rows[row][col] += delta
                with self.assertRaises(ValueError):
                    check(rows)
        for rows in (sample()[:6], sample()[3:], sample()[1:], sample()[:-1]):
            with self.assertRaises(ValueError):
                check(rows)
