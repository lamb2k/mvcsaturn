import os
from pathlib import Path
import unittest

from sparse_front_replay import interval_counts, replay


class IntervalTest(unittest.TestCase):
    def test_one_based_lookup_and_empty_ranges(self):
        calls = {161: 1, 164: 8, 165: 12}
        results = interval_counts(calls, [(0, 160), (160, 161), (161, 163), (163, 165), (165, 4000)])
        self.assertEqual([r["expansions"] for r in results], [0, 1, 0, 11, 0])
        for pair in [(-1, 1), (9, 9), (0, 4001)]:
            with self.assertRaises(ValueError):
                interval_counts(calls, [pair])


@unittest.skipUnless(os.environ.get("M16_MAIN_LIB"), "Set M16_MAIN_LIB to the counted main reader")
class FrontReplayTest(unittest.TestCase):
    def test_crossing_uses_separate_buffer(self):
        path = Path(os.environ["M16_MAIN_LIB"]).resolve()
        # One literal and 127 repeated bytes at distance one.
        blocks = [(0, 3, bytes([0, 17, 248, 0, 109]))]
        raw = bytes([17])*128
        logs = {
            "sparse85.tsv": (b"100 161 init 256\n101 161 hit 0 0 2 64 256\n"
                             b"102 162 hit 0 62 4 64 256\n103 163 hit 0 0 2 64 256\n"
                             b"104 164 miss 0 126 4 64 256\n"),
            "full86.tsv": f"101 161 {0x273f090}\n".encode(),
            "split88.tsv": f"102 162 {0x273f092}\n104 164 0\n".encode(),
        }
        def run():
            return replay(logs.__getitem__, 4000, raw, {0, 1}, blocks, path, True, True)
        result = run()
        self.assertEqual(result["counts"], dict(fills=1, direct=1, split_hits=1, split_misses=1))
        self.assertEqual(result["expansions"], 1)
        logs["full86.tsv"] *= 2
        with self.assertRaises(ValueError):
            run()
