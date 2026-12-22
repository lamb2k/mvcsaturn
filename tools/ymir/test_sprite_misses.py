import unittest
from sprite_misses import inspect


class SpriteTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(active=100, field=100+i, tiles=0, dropped=0)
                     for i in range(901)]

    def test_audio_is_independent(self):
        self.rows[-1]["dropped"] = 8
        self.assertTrue(inspect(self.rows, [])["clean"])
        self.rows[-1].update(tiles=3, dropped=0)
        r = inspect(self.rows, ["1000 500 8 3 settled=800f374 settled=800f375"])
        self.assertFalse(r["clean"])
        self.assertEqual(r["distinct_fight_codes"], 2)

    def test_preexisting(self):
        for row in self.rows:
            row["tiles"] = 1
        r = inspect(self.rows, ["10 7 4 1 settled=4001000"])
        self.assertFalse(r["clean"])
        self.assertEqual(r["active_increase"], 0)
        self.assertEqual(r["distinct_fight_codes"], 0)

    def test_truncated(self):
        self.rows[-1]["tiles"] = 1
        with self.assertRaises(ValueError):
            inspect(self.rows, [])
        with self.assertRaises(ValueError):
            inspect(self.rows[1:], [])

    def test_extended_requires_complete_window(self):
        rows = self.rows + [dict(active=100, field=100+i, tiles=0)
                            for i in range(901, 1801)]
        rows[-1]["tiles"] = 1
        events = ["1900 1800 8 1 settled=800f374"]
        self.assertFalse(inspect(rows, events, fields=1800)["clean"])
        with self.assertRaises(ValueError):
            inspect(rows, events)
        with self.assertRaises(ValueError):
            inspect(rows[:-1], events, fields=1800)
