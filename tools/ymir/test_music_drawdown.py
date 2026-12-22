import unittest

from music_drawdown import drawdown
from music_phase import LOOP
from music_progress import ROW
from test_music_phase import history


class DrawdownTests(unittest.TestCase):
    def test_counter_update_straddles_snapshot(self):
        rows = list(history(231))
        for i in (230, 231):
            r = list(ROW.unpack(rows[i]))
            r[14] += 4096
            if i == 231:
                r[13] += 4096
            rows[i] = ROW.pack(*r)
        result = drawdown(b"".join(rows), 0, 232, 46)
        self.assertEqual(result["split_fields"], 1)
        self.assertEqual(result["first_over_ring"], (0, 230))
        self.assertEqual(result["agreeing_endpoints"][1:], (0, 229))
        self.assertLess(result["agreeing_endpoints"][0], LOOP)

    def test_under_one_lap_can_still_exhaust_opening_credit(self):
        rows = list(history(120))
        result = drawdown(b"".join(rows), 0, 121, 46)
        self.assertIsNone(result["first_over_ring"])
        self.assertEqual(result["first_negative_ceiling"], 92)
        self.assertEqual(result["lowest_lead_ceiling"], 24576 - ROW.unpack(rows[-1])[2])

    def test_flat_then_catchup(self):
        rows = list(history(301, mixed=True))
        last = list(ROW.unpack(rows[-1]))
        last[13] += 40 * 2048
        rows[-1] = ROW.pack(*last)
        result = drawdown(b"".join(rows), 0, 302, 46)
        self.assertEqual(result["span"], (0, 300))
        self.assertEqual(result["first_over_ring"], (0, 230))
        self.assertGreater(result["excess"], 18000)

    def test_peak_after_start_and_wrap(self):
        rows = [list(ROW.unpack(r)) for r in history(340)]
        for r in rows[100:]:
            r[13] += 32768
        for row in rows:
            row[0] += 500
        blob = b"".join(ROW.pack(*r) for r in rows)
        result = drawdown(blob, 500, 841, 46)
        self.assertEqual(result["span"], (600, 840))
        self.assertEqual(result["first_over_ring"], (600, 830))
        self.assertEqual(result["max_drop"], LOOP + rows[-1][2] - rows[100][2])
        self.assertIsNone(drawdown(blob[:330*ROW.size], 500, 830, 46)["first_over_ring"])
        with self.assertRaises(ValueError):
            drawdown(blob, 500, 841, 45)
