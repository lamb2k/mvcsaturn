from collections import Counter
import struct
import unittest

from action_preload import block_sum, compact, placement, restore
from match_blocks import evaluate, select


def block(key):
    data = bytearray(8192)
    struct.pack_into(">HHHH", data, 4, 1, 0, key, 3)
    data[12:] = bytes([key])*8180
    struct.pack_into(">I", data, 0, block_sum(data[4:]))
    return bytes(data)


class MatchBlocks(unittest.TestCase):
    def setUp(self):
        self.source = b"".join(block(k) for k in range(1, 5))
        self.all = Counter({0: 1, 4: 1, 8: 1, 12: 1})

    def test_round_trip_different_blocks(self):
        keys = (12, 4, 8)
        raw, budget = compact(self.source, blocks=keys)
        self.assertGreaterEqual(budget["spare"][-1], 640)
        for i, key in enumerate(keys):
            self.assertEqual(restore(raw, i, blocks=keys), block(1+key//4))
        with self.assertRaisesRegex(ValueError, "directory"):
            restore(raw, 0, blocks=keys[::-1])

    def test_placement_fragmentation(self):
        self.assertIsNone(placement({1: 8180, 2: 8180, 3: 8180, 4: 8180}))

    def test_minimum_beats_total(self):
        a = Counter({0: 100, 4: 4, 8: 4, 12: 5})
        b = Counter({0: 1, 4: 5, 8: 5, 12: 2})
        self.assertEqual(select(self.source, [a, b]), (4, 8, 12))

    def test_hold_objective(self):
        held = Counter({0: 0, 4: 1, 8: 1, 12: 1})
        self.assertEqual(select(self.source, [self.all]*3, held=[held]*3), (4, 8, 12))

    def test_score_kept_out_of_selection(self):
        rows = [(str(i), 4000, 4, self.all, self.all) for i in range(3)]
        rows[2] = ("2", 4000, 100, Counter({12: 100}), Counter())
        # Keep a shared key when either of the first two histories is left out.
        result = evaluate(self.source, rows)
        self.assertEqual(result[2]["blocks"], (0, 4, 8))
        self.assertEqual(result[2]["selected"], 0)
        with self.assertRaisesRegex(ValueError, "distinct"):
            evaluate(self.source, rows+[rows[0]])

    def test_reject_duplicates(self):
        with self.assertRaisesRegex(ValueError, "Invalid block"):
            compact(self.source, blocks=(0, 0))


if __name__ == "__main__":
    unittest.main()
