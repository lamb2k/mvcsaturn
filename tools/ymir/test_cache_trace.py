import unittest
from cache_trace import analyze


class CacheTraceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(field=f, gf=f, req=int(f < 3), rom=77) for f in range(1, 5)]
        self.stats = []
        for f in range(1, 5):
            row = [0] * 21
            row[0] = row[1] = f
            row[8], row[12], row[15] = int(f == 4), 3584 << 16, 1
            self.stats.append(" ".join(map(str, row)))
        self.events = ["1 F 0 0 0 0 0", f"3 U {0x25c10000} 0 128 1 0"]

    def test_half_open(self):
        report = analyze(self.rows, self.stats, self.events)
        self.assertEqual(report["longest_pending"], dict(start=1, fields=2, uploads=0, reads={"overlay": 2}))
        self.assertEqual(report["peak"], 1)

    def test_reject(self):
        for stats, events in [(self.stats[1:], self.events), (self.stats, self.events[:1]),
                              (self.stats, self.events[::-1]), (self.stats, self.events + ["4 H 0 0 0 0 0"]),
                              (self.stats, [self.events[0], "2 U 0 0 128 1 0"])]:
            with self.assertRaises(ValueError):
                analyze(self.rows, stats, events)
