import unittest

from playfield_holds import census


def samples():
    return [dict(field=i+30, callbacks=i+40, playfield=h, pixels=i, spriteHash=i,
                 tick=t, req=int(i<3), rom=0x2000, cap=2048, dst=12)
            for i, (h, t) in enumerate(zip([2,2,2,1,2,2,2], [0,0,2,2,2,3,3]))]


class HoldsTest(unittest.TestCase):
    def test_disjoint_runs_and_clipped_bounds(self):
        report = census(samples(), 2)
        self.assertEqual(report["held_intervals"], 4)
        self.assertEqual(report["requests"], {"flat": {"fill": 1, "clear": 1},
                                              "advanced": {"fill": 1, "clear": 1}})
        a, b = report["spans"]
        self.assertEqual((a["first"], a["last"], a["tick_delta"]), (30,32,2))
        self.assertTrue(a["touches_start"] and b["touches_end"])
        self.assertFalse(a["touches_end"] or b["touches_start"])
        self.assertEqual(census(samples(), 3)["holds"], 0)

    def test_transition_inside_hold(self):
        rows = samples()
        rows[1]["dst"] += 1
        self.assertEqual(census(rows, 2)["spans"][0]["requests"],
                         {"flat": {"transition": 1}, "advanced": {"transition": 1}})

    def test_reject_missing_and_discontinuous(self):
        for key in ("playfield", "dst", "tick", "callbacks"):
            rows = samples()
            del rows[2][key]
            with self.assertRaises(ValueError):
                census(rows)
        for minimum in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                census(samples(), minimum)

    def test_missing_entire_signal_or_gap(self):
        for key in ("playfield", "dst"):
            rows = samples()
            for row in rows:
                del row[key]
            with self.assertRaises(ValueError):
                census(rows)
        with self.assertRaises(ValueError):
            census(samples()[::2])
