import unittest
from palette_waits import WAIT, FALLBACK, classify


def sample(delta, newest, visits, drained):
    base = [0] * 31
    base[1:4] = [10, 232, 2]
    base[6:9] = [2024, 1000, 1000+delta]
    base[11:15] = [4, 5, 1000, 1000+delta]
    base[17], base[20], base[21] = newest, 4, 3
    base[0] = 1
    enter = base.copy()
    enter[0], enter[3:6], enter[24], enter[28] = 2, [1, WAIT, 1], WAIT, 200000
    end = enter.copy()
    end[0], end[4:6], end[24], end[28] = 3, [FALLBACK, visits], FALLBACK, 200000-visits
    end[7] += drained
    if newest == 4:
        enter[13] = enter[8]
    return [base, enter, end]


class PaletteWaitTests(unittest.TestCase):
    def test_distinguish_pending_serial(self):
        future, = classify(sample(25, 5, 200000, 0), 10, 10)
        active, = classify(sample(589, 4, 7403, 589), 10, 10)
        self.assertEqual((future["state"], future["at_limit"]), ("unstarted", True))
        self.assertEqual((active["state"], active["drained"]), ("started", 589))
        self.assertFalse(active["at_limit"])

    def test_tail_can_pass_publication(self):
        for delta in (-435, 0):
            r, = classify(sample(delta, 4, 1, 0), 10, 10)
            self.assertEqual(r["state"], "no outstanding publication")
            self.assertEqual(r["published_minus_tail"], delta)

    def test_invalid_pairs_and_slots(self):
        for row, key in ((0, 0), (0, 4), (1, 6), (1, 12), (1, 14), (1, 16),
                         (1, 24), (2, 28), (2, 9), (2, 7)):
            rows = sample(25, 5, 200000, 0)
            if key == 7:
                rows[row][key] -= 1  # The consumer can advance during a wait.
            else:
                rows[row][key] ^= 1
            with self.subTest(row=row, key=key), self.assertRaises(ValueError):
                classify(rows, 10, 10)

    def test_truncation(self):
        rows = sample(25, 5, 200000, 0)
        for bad in (rows[:-1], rows[1:], rows[:1]+rows[2:], []):
            with self.assertRaises(ValueError):
                classify(bad, 10, 10)
        with self.assertRaises(ValueError):
            classify(rows, 10, 11)
