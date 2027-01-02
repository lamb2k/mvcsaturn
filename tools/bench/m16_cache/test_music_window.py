import unittest

from music_window import events, window


class MusicWindowTest(unittest.TestCase):
    files = [(100, 200, "MUS2D.BIN")]
    reads = [(20, "MUS2D.BIN", 5, 10), (40, "MUS2D.BIN", 15, 10)]
    drive = [(21, 25, "repeat_program", (10, 1)), (25, 27, "cut_effects", (30, 8)),
             (27, 34, "first_music", (115, 10))]

    def test_baseline_and_field_order(self):
        snd = b"field s6 s12 s13\n10 5 14 10\n11 6 14 14\n12 6 18 16\n"
        self.assertEqual(events(snd, 10, 12), [dict(field=11, delta=1, written=14, position=14)])
        self.assertFalse(events(snd, 11, 12))
        with self.assertRaises(ValueError):
            events(snd, 10, 13)

    def test_distinguish_drive_and_loader(self):
        result = window(dict(field=40), self.reads, self.drive, self.files)
        self.assertTrue(result["paired"])
        self.assertEqual(result["commands"], {"repeat_program": 1, "cut_effects": 1})
        self.assertEqual((result["after_drive"], result["completion_gap"]), (6, 20))

    def test_no_assumed_pairing(self):
        for drive in ([], self.drive*2, [(27, 34, "cut_music", (115, 10))]):
            self.assertFalse(window(dict(field=40), self.reads, drive, self.files)["paired"])
        for field in (20, 41):
            self.assertFalse(window(dict(field=field), self.reads, self.drive, self.files)["paired"])
