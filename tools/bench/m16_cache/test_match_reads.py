import unittest

from match_reads import classify, matched_trace, membership


class MatchReadTest(unittest.TestCase):
    def test_shared_stage_keys_and_crossing_fills(self):
        tables = {63: [0], 18: [0, 1], 38: [1], 36: [1, 2], 40: [2], 51: [1, 3]}
        plan = dict(roster=[18, 36, 38, 40], stage=3)
        recording = (set(range(5)), [], [(64, 2), (127, 2), (192, 4), (256, 2)], {})
        self.assertEqual(membership(tables, plan, recording), dict(
            keys={"common+point": 1, "point+partner+stage": 1, "partner": 1,
                  "stage": 1, "outside": 1},
            fills={"point+partner+stage": 1, "mixed": 1, "stage": 1, "outside": 1}))

    def test_overlap_and_whole_request(self):
        tables = {63: [0], 18: [0, 1], 36: [1, 2], 40: [2, 3], 22: [3, 4]}
        plan = dict(loaded=[63, 18], skipped=[36, 40])
        recording = (set(range(6)), [], [(127, 2), (128, 1), (255, 4), (320, 1)], {})
        report = classify(tables, plan, recording, {"extra": {2, 4}})
        self.assertEqual(report["loaded"], 2)
        self.assertEqual(report["skipped_only"], 2)
        self.assertEqual(report["other_entries"], 1)
        self.assertEqual(report["unlisted"], 1)
        self.assertEqual(report["outside_lineup"], 2)
        self.assertEqual(report["extra"], dict(supplement_keys=2, outside_supplement=3,
                         uncovered_keys=2, from_skipped=1, other_entries=0, unlisted=1))

    def test_wrong_team(self):
        for raw in (b"", bytes(65536)):
            with self.assertRaises(ValueError):
                matched_trace(lambda name: raw, 4000, dict(roster=[2, 4, 6, 8]))

    def test_wrong_stage(self):
        raw = bytearray(65536)
        raw[0x40b1:0x40b9:2] = bytes([18, 36, 38, 40])
        with self.assertRaisesRegex(ValueError, "stage"):
            matched_trace(lambda name: raw, 4000, dict(roster=[18, 36, 38, 40], stage=3))
