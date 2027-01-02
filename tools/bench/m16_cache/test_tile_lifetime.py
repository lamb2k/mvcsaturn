import unittest

from test_tile_index import END, INIT, fill, packed
from tile_lifetime import Pool, lifetime, replay


FRAME = 0xf2000000
COMMIT = 0xf3000000
FETCH = 0xf6000000
INLINE = 0xf8000000


class TestTileLifetime(unittest.TestCase):
    def test_clock_and_hold(self):
        pool = Pool(3)
        pool.advance("frame")
        pool.install(7)
        pool.advance("commit")
        pool.advance("frame")
        pool.install(8)
        pool.advance("commit")
        self.assertTrue(pool.touch(7, 4))
        pool.advance("frame")
        pool.install(9)
        with self.assertRaises(ValueError):
            pool.install(10)  # held, previous and current are all protected
        pool.advance("abandon")
        self.assertEqual(pool.stamps, [6, 2, 2])
        pool.advance("frame")
        pool.touch(7)
        pool.advance("commit")
        pool.advance("frame")
        self.assertEqual(pool.install(10), (1, 8))

    def test_suppress_redundant_upload_and_check_slot(self):
        raw = packed(*INIT, FRAME, *fill(1, 0), COMMIT, END,
                     FRAME, *fill(2, 1), INLINE, 1, 0, COMMIT, END)
        r = replay(raw, 2, 3, {1: [2, 1]})
        self.assertEqual(r["prefetch_hits"], 1)
        self.assertEqual(r["prefetch_puts"], 1)
        self.assertEqual(r["suppressed_puts"], 1)
        self.assertEqual(r["target_hits"], 2)
        self.assertEqual(r["verified_puts"], 2)
        self.assertEqual(r["displaced_hits"], 0)

    def test_failed_fetch_and_field_boundary(self):
        raw = packed(*INIT, FRAME, COMMIT, END, FRAME, 3, FETCH, 3, 4, FETCH,
                     4, END, *fill(4, 0)[3:], COMMIT, END)
        r = replay(raw, 2, 4, {1: [3]})
        self.assertEqual(r["avoided_fetches"], 1)
        self.assertEqual(r["moved_puts"], 1)

    def test_displaced_lookup_requires_guard(self):
        # One extra prefetch takes slot zero on the sweep after wrap.
        from tile_index import CAPACITY
        words = [*INIT, FRAME]
        for i in range(CAPACITY - 1):
            words.extend(fill(i + 1, i))
        words.extend([COMMIT, END, FRAME, COMMIT, END, FRAME, *fill(CAPACITY, CAPACITY - 1),
                      1, COMMIT, END])
        raw = packed(*words)
        r = replay(raw, 3, 4, {2: [5000]})
        self.assertEqual(r["displaced"], [dict(key=1, first=3, count=1)])
        self.assertEqual(r["changed_victims"], 1)
        protected = replay(raw, 3, 4, {2: [5000, 1]})
        self.assertEqual(protected["displaced_hits"], 0)

    def test_refuse_incomplete_and_wrong_baseline(self):
        for words in [(*fill(1, 1), COMMIT, END), (INLINE, 3, 0, COMMIT, END),
                      (2, FETCH, 3, COMMIT, END), (COMMIT, COMMIT, END),
                      (END,), (COMMIT,)]:
            with self.subTest(words=words), self.assertRaises(ValueError):
                replay(packed(*INIT, FRAME, *words, END), 2, 3, {1: [2]})

    def test_owner_lifetime(self):
        log = (b"  f 22 +0 slot 3 1 reg 1 -> 2 reg 1 pages 83\n"
               b"  f 25 +1 slot 2 2 reg 11 -> 0 pages 0\n"
               b"  f 40 +9 slot 3 2 reg 1 -> 1 reg 17 pages 83\n")
        self.assertEqual(lifetime(log, 1), (22, 40))
        with self.assertRaises(ValueError):
            lifetime(log, 17)


if __name__ == "__main__":
    unittest.main()
