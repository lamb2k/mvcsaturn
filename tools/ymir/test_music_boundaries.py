import unittest

from music_boundaries import inspect
from music_progress import ROW
from test_music_phase import history


class Boundaries(unittest.TestCase):
    def test_report_changes_after_first_rejection(self):
        rows = [list(ROW.unpack(r)) for r in history(7)]
        rows[1][10] = 0
        rows[3][17] = 47
        rows[4][18] = 99
        rows[6][13] = 0
        result = inspect(b"".join(ROW.pack(*r) for r in rows), 0, 8, 46)
        self.assertFalse(result["scored"])
        self.assertNotIn("progress", result)
        self.assertEqual(result["counts"]["track_changes"], 2)
        self.assertEqual(result["first"]["origin_changes"], (4, 55, 99))
        self.assertEqual(result["first"]["written_decreases"], (6, 24576, 0))
        self.assertNotIn("position_decreases", result["counts"])

    def test_whole_clock_and_integrity(self):
        rows = list(history(300, mixed=True))
        good = inspect(b"".join(rows), 0, 301, 46)
        self.assertTrue(good["scored"])
        self.assertEqual(good["counts"], {})
        self.assertFalse(inspect(b"".join(history(300, 50)), 0, 301, 46)["scored"])
        for damaged in (rows[:-1], rows[:2]+rows[1:300]):
            with self.assertRaises(ValueError):
                inspect(b"".join(damaged), 0, 301, 46)
