import unittest
from clip_reads import analyze


class ClipReadsTest(unittest.TestCase):
    def setUp(self):
        self.ticks = []
        self.rows = []
        for i in range(8):
            self.ticks.append(dict(field=100+i, gf=i, pic=i, spriteHash=int(i >= 1)+int(i >= 5)))
            row = [100+i, i, i, i] + [0]*114
            row[30:32] = [601, 2]
            row[38:46] = [65535]*8
            row[37] = 26
            row[12] = int(i >= 3) + int(i >= 5)
            row[17] = int(i >= 5)
            row[28] = (1 << 24) if i in (1, 2) else 0
            row[32:34] = [int(i >= 3), 10*int(i >= 3)]
            if 1 <= i < 5:
                row[45] = 135
            self.rows.append(row)

    def run_report(self):
        return analyze(self.ticks, [" ".join(map(str, r)) for r in self.rows])

    def test_mixed_gap(self):
        self.assertEqual(self.run_report(), [dict(start=101, fields=4, clipped_start=False,
                         clipped_end=False, requests=[135], reads=2, cache_loads=1,
                         music_steps=1, music_sectors=10, music_pending=2, underruns=0)])

    def test_clipped_at_both_ends(self):
        for t in self.ticks:
            t["spriteHash"] = 1
        gap, = self.run_report()
        self.assertTrue(gap["clipped_start"] and gap["clipped_end"])
        self.assertEqual(gap["fields"], 7)

    def test_invalid_samples(self):
        for col, value in [(1, 900), (3, 11), (12, 0), (28, 2 << 24), (37, 1), (38, 601)]:
            with self.subTest(column=col):
                original = self.rows[4][col]
                self.rows[4][col] = value
                with self.assertRaises(ValueError):
                    self.run_report()
                self.rows[4][col] = original
