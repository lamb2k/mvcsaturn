from unittest import TestCase

from slot_pressure import BASES, loads, pressure, selections


def record(field, op, returning, group, arg, result, active=0):
    slots = [f"{g}:{base}:{i}:{active}" for i, (g, base) in
             enumerate(zip((233, 4, 14, 5), BASES))]
    cols = [field, 10, op, returning, group, arg, 40544, result] + [0]*8 + slots + ["0"]*8
    return (" ".join(map(str, cols)) + "\n").encode()


class TestPressure(TestCase):
    def setUp(self):
        self.picks = [(20, 18, 3, (233, 4, 14, 5)), (40, 5, 0, (233, 4, 14, 18))]
        self.hits = [(21, 18, 3, 0), (41, 5, 0, 1)]

    def test_displaced_then_restored(self):
        a, b = pressure(self.picks, self.hits, [(39, 18)])
        self.assertEqual((a["victim"], a["saved_hit"]), (5, False))
        self.assertEqual((b["victim"], b["saved_hit"]), (233, True))

    def test_speculative_selection(self):
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            pressure(self.picks, self.hits[:1], [(39, 18)])

    def test_wrong_slot_or_stale_history(self):
        with self.assertRaisesRegex(ValueError, "Wrong selection"):
            pressure(self.picks, [(21, 18, 2, 0), self.hits[1]], [(39, 18)])
        with self.assertRaisesRegex(ValueError, "Broken"):
            pressure([self.picks[0], (40, 5, 0, (233, 4, 14, 1))], self.hits, [(39, 18)])

    def test_disc_accounting(self):
        for transfers in ([], [(39, 5)], [(20, 18)], [(42, 18)], [(39, 18), (41, 5)]):
            with self.assertRaises(ValueError):
                pressure(self.picks, self.hits, transfers)

    def test_interval_and_ownership(self):
        raw = record(20, "pick", 0, 18, 1, 0) + record(21, "pick", 1, 18, 1, 3)
        self.assertEqual(list(selections(raw, 20, 22)), [(21, 18, 3, (233, 4, 14, 5))])
        with self.assertRaisesRegex(ValueError, "boundary"):
            list(selections(raw, 20, 21))
        with self.assertRaisesRegex(ValueError, "Active"):
            list(selections(raw.replace(b":0 ", b":1 "), 20, 22))

    def test_lookups(self):
        raw = record(21, "load", 0, 18, BASES[3], 0) + record(22, "load", 1, 18, BASES[3], 1)
        self.assertEqual(list(loads(raw, 20, 23)), [(21, 18, 3, 1)])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            list(loads(raw, 22, 23))
