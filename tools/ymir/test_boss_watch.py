import unittest

from boss_watch import phases, post_award


class BossWatchTests(unittest.TestCase):
    def test_post_award_capped_and_ending(self):
        samples = [(38, 228, 8), (40, 234, 8)]
        hp = {37: 1, 38: 0, 39: 0, 40: 0}
        self.assertEqual(post_award(hp, samples, 38), dict(through=40, ending_entry=None))
        with self.assertRaisesRegex(ValueError, "at 39"):
            post_award({**hp, 39: 144}, samples, 38)
        samples.append((41, 235, 28))
        hp.update({41: 0, 42: 144})
        self.assertEqual(post_award(hp, samples, 38), dict(through=41, ending_entry=41))
        with self.assertRaisesRegex(ValueError, "at 41"):
            post_award({**hp, 41: 1}, samples, 38)
    def setUp(self):
        self.values = {1: 0, 3: 144, 5: 1, 8: 1, 10: 144, 11: 144, 16: 23, 18: 0}
        self.attempt = dict(entry=1, full=3, refill_window=[5, 11], second_damage=16,
                            last=16, hp=23, loss=None, award=None)

    def test_tail_zero_is_not_an_award(self):
        r, = phases(self.values, [self.attempt])
        self.assertEqual(r, dict(entry=1, full=3, refill=(8, 10), damage=(11, 16),
                                 zero=(16, 18), last=(18, 0), award=None, loss=None))
        loss, = phases(self.values, [dict(self.attempt, loss=18)])
        self.assertIsNone(loss["zero"])
        won = dict(self.attempt, award=18, last=18, hp=0)
        self.assertEqual(phases(self.values, [won]), [dict(r, award=18)])

    def test_zero_before_award_must_persist(self):
        won = dict(self.attempt, award=25, last=25, hp=0)
        values = {**self.values, 21: 0, 25: 0}
        r, = phases(values, [won])
        self.assertEqual((r["zero"], r["award"]), ((16, 18), 25))
        with self.assertRaises(ValueError):
            phases({**values, 21: 1}, [won])
        with self.assertRaises(ValueError):
            phases(values, [dict(won, last=18)])

    def test_retry_inherits_prior_health_before_first_full(self):
        prior = dict(self.attempt, loss=18)
        retry = dict(entry=20, last=32, full=30, hp=144, award=None, loss=None,
                     refill_window=None, second_damage=None)
        values = {**self.values, 18: 23, 20: 23, 24: 23, 29: 144, 30: 144, 32: 144}
        r, s = phases(values, [prior, retry])
        self.assertEqual(r["loss"], 18)
        self.assertEqual((s["full"], s["refill"]), (29, None))

    def test_contradictions(self):
        for change in (dict(refill_window=[5, 8]), dict(loss=15), dict(award=16),
                       dict(second_damage=11), dict(hp=10)):
            with self.assertRaises(ValueError):
                phases(self.values, [dict(self.attempt, **change)])
        for bad in (dict(reversed(self.values.items())), {**self.values, 18: 144},
                    {**self.values, 8: 0}, {**self.values, 8: 2}):
            with self.assertRaises(ValueError):
                phases(bad, [self.attempt])
