"""Synthetic packed insertion and co-miss checks."""
import struct
import unittest

import clusters
from compare import LOAD, PUT, RECORD, STEP


def trace(actions):
    header = " ".join(STEP)
    steps = [f"{i} {i + 1}" + " 0" * 16 for i in range(4001)]
    raw = bytearray()
    count = 0
    for i, (update, action, key) in enumerate(actions, 1):
        put = action in ("insert", "raw", "refresh")
        caller = clusters.RAW_PUT if action == "raw" else clusters.PACKED_PUT
        for returning in (0, 1):
            row = bytearray(RECORD)
            struct.pack_into(">10I", row, 0, i, update + 1, update + 1,
                             0 if returning else (PUT if put else LOAD),
                             key + int(put), 0, 1024, 0, int(action == "hit"), caller)
            if returning and action in ("insert", "raw"):
                count += 1
            struct.pack_into(">I", row, 1324, count)
            raw.extend(row)
    data = {"step.tsv": ("\n".join([header] + steps) + "\n").encode(), "ranks.bin": bytes(raw)}
    return clusters.recording(data.__getitem__)


class CoMiss(unittest.TestCase):
    def test_pairs_and_later_use(self):
        once = [(10, "miss", 1), (10, "insert", 9), (10, "insert", 1),
                (10, "miss", 2), (10, "refresh", 9), (10, "insert", 2)]
        a = trace(once + once + [(11, "hit", 9), (12, "miss", 3), (12, "insert", 3)])
        b = trace(once)
        self.assertEqual(clusters.summarize([a, b], 2), [
            dict(first=1, later=2, recordings=2, updates=2,
                 first_neighbours_used=[9], later_neighbours_used=[])])
        self.assertEqual(clusters.summarize([a, trace([(8, "hit", 3)])], 2), [])

    def test_warmup_raw_and_replacement(self):
        calls = [(4, "miss", 1), (4, "insert", 1), (4, "miss", 2), (4, "insert", 2),
                 (6, "miss", 1), (6, "insert", 8), (6, "insert", 1),
                 (6, "miss", 8), (6, "raw", 8), (7, "hit", 8)]
        counts, supplied = trace(calls)
        self.assertFalse(counts)
        self.assertFalse(supplied)

    def test_invalid_stream(self):
        for actions in [[(10, "miss", 3), (10, "insert", 4)],
                        [(10, "hit", 3), (10, "insert", 3)]]:
            with self.assertRaises(ValueError):
                trace(actions)


if __name__ == "__main__":
    unittest.main()
