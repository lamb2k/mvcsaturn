"""Synthetic tests for block selection, reclamation and ordinary fallback."""
import unittest

from block_trial import plan, screen
from preload_replay import FULL, POOL, available, layout, replay, residency


def read(key, step, sector=None):
    return dict(key=key, update=step, lookup=step+100, sector=sector or 3840+4*key)


class Selection(unittest.TestCase):
    def test_votes_use_distinct_inputs_and_first_use(self):
        runs = [[read(7, 5), read(7, 7), read(8, 8), read(9, 17)],
                [read(7, 9), read(8, 5), read(9, 15)],
                [read(8, 6), read(9, 999)],
                [read(7, 1000)]]
        self.assertEqual(plan(runs), [(9, 3876, 820), (8, 3872, 822)])
        runs[2][1]["sector"] = 3872
        with self.assertRaises(ValueError):
            plan(runs)

    def test_expire_on_either_page_including_same_field(self):
        reads = [read(7, 9), read(7, 10), read(7, 11)]
        for expiry in ({820: 110, 821: 140}, {820: 140, 821: 110}):
            self.assertEqual(screen([(7, 3868, 820)], reads, expiry)["eligible"], [(9, 3868)])
        with self.assertRaises(ValueError):
            screen([(7, 3872, 820)], reads, expiry)

    def test_tables(self):
        for name, length in [("first_use.txt", 3), ("first_use_neighbours.txt", 7)]:
            self.assertEqual(set(layout(name).values()), set(range(831, 831+2*length, 2)))


class Fallback(unittest.TestCase):
    def test_claims(self):
        owners = bytes([1, 0, 0xfe]) + bytes(len(POOL) - 3)
        masks = available({1}, owners, 257)
        self.assertFalse(set(POOL[:3]) & masks.keys())
        self.assertEqual(masks[950], 0xfffc)
        with self.assertRaises(ValueError):
            list(residency(bytes(8), 10, 11))

    def test_permanent_loss(self):
        calls = [(f, f, 2, 0, 2048, False) for f in (1, 2, 3)]
        space = {831: FULL, 832: FULL, 900: FULL}
        changes = [(1, space), (2, {831: FULL, 900: FULL}), (3, space)]
        stats, misses = replay((1, calls, {}, changes), {}, {2: 831}, "reclaim")
        self.assertEqual(misses, {1})
        self.assertEqual(stats["first_loss"], 2)
        self.assertEqual(stats["preload_bytes"], 2048)
        self.assertEqual(stats["blocks_left"], 0)

    def test_data_writes_reclaim_without_reserving(self):
        calls = [(1, 1, 8, 0, 1024, False), (2, 2, 2, 512, 512, False)]
        record = (1, calls, {}, [(1, {831: FULL, 832: FULL, 830: FULL})])
        rows = {8: [(8, 3), (9, 7)]}
        stats, misses = replay(record, rows, {2: 831}, "reclaim")
        self.assertEqual(misses, {0, 1})
        self.assertEqual(stats["first_loss"], 1)
        fixed, misses = replay(record, rows, {2: 831}, "fixed")
        self.assertEqual(misses, {0})
        self.assertEqual(fixed["preload_bytes"], 512)
        with self.assertRaises(ValueError):
            replay(record, rows, {2: 831}, "staged")

    def test_warm_tag_and_cross_sector_request(self):
        calls = [(1, 1, 5, 1024, 1024, True), (2, 2, 6, 1024, 2048, False)]
        at = POOL.index(831) * 16
        record = (1, calls, {5: (at, at + 2)}, [(1, {831: FULL, 832: FULL, 833: FULL})])
        result, misses = replay(record, {}, {6: 831, 7: 831}, "reclaim")
        self.assertEqual(misses, {1})
        self.assertEqual(result["first_loss"], 1)
        cold, misses = replay(record, {}, {6: 831, 7: 831}, "reclaim", warm=False)
        self.assertEqual(misses, {0, 1})
        self.assertNotIn("preload_requests", cold)


if __name__ == "__main__":
    unittest.main()
