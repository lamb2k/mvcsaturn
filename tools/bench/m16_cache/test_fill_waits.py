import struct
import unittest

from compare import LOAD, RECORD
from fill_waits import answer_windows, choose, match, summarize


def load(key, size=1024, hit=False):
    raw = bytearray(RECORD * 2)
    struct.pack_into(">7I", raw, 0, 1, 90, 18, LOAD, key, 0, size)
    struct.pack_into(">I", raw, RECORD + 32, int(hit))
    return raw


class TestFillWaits(unittest.TestCase):
    answers = [b"89 107 3 0 1024 same"]
    packed = [dict(lookup=90, update=17, key=3, sector=3900, done=106)]
    drive = [(92, 105, 3900, "first_data")]

    def test_direct_wait(self):
        windows = answer_windows(load(3), self.answers, 40)
        rows = match(self.packed, windows, self.drive, [(85, 98), (101, 110)], 60, 102)
        self.assertEqual(summarize(rows), dict(requests=1, wait=13, drive=10, held=7))
        self.assertEqual(rows[0]["kind"], "first_data")

    def test_only_fill_misses(self):
        self.assertEqual(answer_windows(load(3, hit=True), self.answers, 40), {})
        self.assertEqual(answer_windows(load(3, 4160), [b"22 32 23 0 4096 same"], 40), {})
        self.assertEqual(answer_windows(load(3, 4096), [b"89 98 3 0 4096 same"], 40), {})
        with self.assertRaises(ValueError):
            answer_windows(load(3839, 4096), [b"89 98 3839 0 4096 same"], 40)

    def test_reject_unmatched_or_corrupt_answers(self):
        for lines in ([], [b"89 95 3 0 1024 bad"], [b"89 95 4 0 1024 same"],
                      [b"91 98 3 0 1024 same"], self.answers * 2):
            with self.assertRaises(ValueError):
                answer_windows(load(3), lines, 40)

    def test_no_borrowed_wait(self):
        windows = answer_windows(load(3), self.answers, 40)
        for drive in ([], [(88, 105, 3900, "first_data")], [(92, 107, 3900, "first_data")],
                      [(92, 105, 3904, "first_data")], self.drive * 2):
            with self.assertRaises(ValueError):
                match(self.packed, windows, drive, [], 60, 150)
        with self.assertRaises(ValueError):
            match(self.packed * 2, windows, self.drive * 2, [], 60, 150)

    def test_voting_and_stable_tie_break(self):
        a, b, c = [dict(sector=k, drive=10, held=5) for k in (3900, 3904, 3908)]
        self.assertEqual(choose([[a] * 30, [b, c], [c, b]], 1, 2), [3904])
        self.assertEqual(choose([[a], [b, c], [c, b, c]], 1, 2), [3908])
        self.assertEqual(choose([[a, dict(b, held=6)], [a, b]], 1, 2), [3904])
        with self.assertRaises(ValueError):
            choose([[a]], 1, 2)


if __name__ == "__main__":
    unittest.main()
