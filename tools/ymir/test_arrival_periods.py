import unittest
from itertools import product

from arrival_periods import longest, measure
from slot_recurrence import Sample


class Periods(unittest.TestCase):
    def test_exhaustive_short_sequences(self):
        for n in range(10):
            for seq in product(range(2), repeat=n):
                options = [(b-a, -p, -a) for p in range(1, 4)
                           for a in range(n) for b in range(a+2*p, n+1)
                           if seq[a:b-p] == seq[a+p:b]]
                actual = longest(seq, 3)
                if not options:
                    self.assertIsNone(actual)
                else:
                    a, b, p = actual
                    self.assertEqual((b-a, -p, -a), max(options))

    def test_order_and_breaks(self):
        rows = [Sample(i, i, (i % 2,), ((i+1) % 2, 0), True) for i in range(8)]
        r = measure(rows)
        self.assertEqual(r["group"], dict(first=1, last=7, arrivals=7,
                                         period=2, copies=3, pattern=[(1,), (0,)]))
        self.assertEqual(r["destination"]["period"], 2)
        for change in (dict(context_ok=False), dict(pending=None)):
            altered = rows.copy()
            altered[3] = altered[3]._replace(**change)
            self.assertIsNone(measure(altered)["group"])
        with self.assertRaises(ValueError):
            measure(rows[:3]+rows[4:])
        with self.assertRaises(ValueError):
            measure(rows, 0)

    def test_ambiguous_arrivals(self):
        rows = [Sample(1, 0, (1, 2), (3, 0), True),
                Sample(2, 0, (3, 4), (4, 0), True),
                Sample(3, 1, (4, None), None, True),
                Sample(4, 2, (4, 5), None, True)]
        self.assertEqual(measure(rows)["counts"],
                         dict(unordered_arrivals=2, relocated=1, unmatched=1))
