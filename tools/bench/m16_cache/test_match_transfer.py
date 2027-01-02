import unittest

from compare import STEP
from match_transfer import coverage, design, digest, live_pages, overlap, predict, select, span, stage_prefix


class TransferTest(unittest.TestCase):
    def test_occurrences_keep_crossing_requests_separate(self):
        common = dict(misses=[(63, 1), (64, 1)])
        crossing = dict(misses=[(63, 2), (62, 4), (0, 1)])
        self.assertEqual(overlap([common, crossing, common], crossing, "misses"),
                         {"010": 2, "111": 1})

    def test_diagnostic_prefix_rejects_additional_work(self):
        lines = [" ".join(STEP)] + [f"{i} {min(i+1, 4001)}" + " 0"*(len(STEP)-2)
                                    for i in range(4002)]
        files = {"step.tsv": "\n".join(lines).encode(), "store_bad.txt": b"",
                 "ram.bin": bytes(41*65536), "gran67.tsv": b"4001 4000 fill"}
        view = stage_prefix(files.__getitem__)
        self.assertEqual(len(view("step.tsv").splitlines()), 4002)
        self.assertEqual(len(files["step.tsv"].splitlines()), 4003)
        files["gran67.tsv"] = b"4001 4001 fill"
        with self.assertRaises(ValueError):
            stage_prefix(files.__getitem__)
        files["gran67.tsv"] = b"4001 4000 fill"
        files["step.tsv"] = files["step.tsv"].replace(b"4001 4001 ", b"4001 4002 ")
        with self.assertRaises(ValueError):
            stage_prefix(files.__getitem__)

    def test_dynamic_pages_count_until_registration(self):
        tables = {63: [0], 18: [64], 38: [128]}
        events = (b"20 1 fill 1 0\n21 1 fill 551 0\n22 1 enter 48 0 1 220288 4\n"
                  b"23 1 fill 999 0\n")
        self.assertEqual(live_pages(tables, [192], events), (5, 22))
        tables[63] = [k*64 for k in range(320)]
        with self.assertRaises(ValueError):
            live_pages(tables, [192], events)
        with self.assertRaises(ValueError):
            live_pages(tables, [192], b"20 1 fill 1 0\n")

    def test_wrong_stage_reservation_rejected(self):
        tables = {63: [0], 18: [64], 38: [128]}
        with self.assertRaises(ValueError):
            live_pages(tables, [192], b"22 1 enter 48 0 1 220224 4\n")

    def test_stage_delta_keeps_new_partner_demand(self):
        old = [(64, 2), (128, 2)]
        swapped = [(64, 4), (192, 1)]
        stage = [(128, 2), (128, 4), (255, 2)]
        self.assertEqual(predict(old, swapped, stage),
                         {(1,): 1, (2,): 1, (3,): 1, (3, 4): 1})
        self.assertEqual(predict(old, swapped, old), {(1,): 1, (3,): 1})

    def test_crossings_and_page_limit(self):
        groups = {(63, 64): 20, (65,): 4, (7,): 2, (0x5500,): 88}
        self.assertEqual(select([[0]], [6], groups, 2, 1), [7])
        self.assertEqual(select([[0]], [6], groups, 2, 2), [63, 64])
        self.assertEqual(select([[0]], [6], groups, 1, 2), [65])
        self.assertEqual(select([[0]], [63], groups, 3, 2), [7, 65])
        self.assertEqual(select([[0]], [63], groups, 0, 2), [])

    def test_coverage_is_whole_requests(self):
        inputs = dict(samples=[(0, 1)], fills=[(63, 2), (1, 3)], misses=[(63, 2)])
        self.assertEqual(coverage(inputs, [0]), dict(samples=[1, 1], fills=[1, 2], misses=[0, 1]))
        self.assertEqual(coverage(inputs, [0, 1])["misses"], [1, 1])
        for item in ((-1, 1), (0, 65), (4194303, 2), (4, 0)):
            with self.assertRaises(ValueError):
                span(item)

    def test_prediction_has_only_three_inputs(self):
        run = dict(fills=[(64, 1)]*100 + [(128, 1)], misses=[(128, 1)])
        tables = {i: [0] for i in (63, 18, 38, 48)}
        self.assertEqual(design(tables, [run]*3), {24: [1, 2], 210: [1, 2]})
        with self.assertRaises(ValueError):
            design(tables, [run]*4)
        self.assertNotEqual(digest([1, 2]), digest([2, 1]))
