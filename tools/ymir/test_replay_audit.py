import unittest
from replay_audit import audit


def events(n):
    return [row for i in range(n) for row in
            (f"P {10+i} {i} 8", f"F {10+i} {i} 0 2 33 1 2 3 4 5 6 7")]


class ReplayAuditTest(unittest.TestCase):
    def test_tail(self):
        result = audit(events(3), events(4), ["12 2 1 8"])
        self.assertEqual(result["corrected"], [2])
        self.assertEqual(result["live_tail"], 1)
        self.assertEqual(audit(events(4), events(2), [])["reference_tail"], 2)

    def test_bad_corrections(self):
        for log in [["12 2 8 8"], ["11 2 0 8"], ["13 3 0 8"], ["10 0 1 8"]*2,
                    ["10 0 1 9"], ["10 0 -1 8"], ["11 1 0 8", "10 0 1 8"]]:
            with self.subTest(log=log), self.assertRaises(ValueError):
                audit(events(3), events(4), log)

    def test_padding_cannot_hide_divergence(self):
        changed = events(4)
        changed[2] = "P 11 1 2"
        with self.assertRaises(ValueError):
            audit(events(3), changed, [])
        changed = events(4)
        changed[3] = "F 11 1 0 3 55 1 2 3 4 5 6 7"
        result = audit(events(3), changed, [])
        self.assertEqual(result["differences"]["objects"]["first"], 1)
