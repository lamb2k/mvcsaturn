import unittest
from draw_cost import report


ROWS = ["10 230 1 2 3 2 2 1 8 350 0 3",
        "10 231 2 2 3 2 2 1 8 350 1 3",
        "10 0 3 2 3 3 2 1 9 600 1 3",
        "11 230 4 2 4 4 3 2 10 200 1 2"]


class DrawCostTest(unittest.TestCase):
    def test_events_and_scan_wrap(self):
        result = report(ROWS, 2)
        self.assertEqual(result["sequences"], 2)
        self.assertEqual(result["p95"], 600)
        event, = result["abandonments"]
        self.assertEqual(event["previous_pc"], "0x1")
        self.assertTrue(event["pending_swap"] and event["cef"])

    def test_pending_reset(self):
        rows = ROWS.copy()
        rows[2] = rows[2][:-1] + "1"
        result = report(rows, 2)
        self.assertEqual(result["longest_finished_pending"],
                         dict(samples=2, first=(10, 230), last=(10, 231)))
        self.assertEqual(result["abandonments"][0]["pending_from"], (10, 230))
        self.assertIsNone(report([row[:-1]+"0" for row in ROWS], 2)["longest_finished_pending"])

    def test_consecutive_finished_draws(self):
        self.assertEqual(report(ROWS, 2)["longest_finished_pending"]["samples"], 3)

    def test_gaps_and_resets(self):
        for rows in [[], ROWS[:3], ROWS[:2]+ROWS[3:], ROWS+[ROWS[-1]], ROWS[:2]+ROWS,
                     ROWS[:3]+[ROWS[-1].replace("11 ", "13 ")]]:
            with self.assertRaises(ValueError):
                report(rows, 2)
