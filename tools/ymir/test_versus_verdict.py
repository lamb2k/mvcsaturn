from dataclasses import replace
import unittest

from versus_verdict import ResultSample, local_ko


class VerdictTest(unittest.TestCase):
    def setUp(self):
        before = ResultSample(5457, 8, 3, (0, 0), 0, 0, 1, 0, (0, 0, 4, 80))
        win = replace(before, irq=5458, rounds=(0, 1), side=1, winner=2, hp=(0, 0, 0, 80))
        reduced = replace(win, irq=5459, humans=2)
        self.rows = [before, win, reduced, replace(reduced, irq=5460, mode=12)]

    def test_synthetic_both_teams(self):
        self.assertEqual(local_ko(self.rows), (5458, 2, 5460))
        mirrored = [replace(s, hp=(0, 0, s.hp[3], s.hp[2]), rounds=s.rounds[::-1],
                            side=0, winner=int(bool(s.winner)), humans=1 if s.humans == 2 else 3)
                    for s in self.rows]
        self.assertEqual(local_ko(mirrored), (5458, 1, 5460))

    def test_reject_unearned_award(self):
        for i, change in [(0, dict(humans=1)), (0, dict(winner=2, side=1)),
                          (1, dict(hp=(0, 75, 144, 144))), (1, dict(hp=(0,)*4)),
                          (1, dict(timeout=1)), (1, dict(side=0)), (1, dict(target=2)),
                          (1, dict(rounds=(1, 0))), (1, dict(humans=2)),
                          (2, dict(humans=3)), (2, dict(winner=0)),
                          (2, dict(irq=5460)), (3, dict(mode=4)), (3, dict(humans=3))]:
            rows = self.rows.copy()
            rows[i] = replace(rows[i], **change)
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                local_ko(rows)

    def test_short_ram(self):
        self.assertRaises(ValueError, ResultSample.from_ram, 0, bytes(65535))
