import unittest

from effect_delays import effects, report
from test_compare import capture


def compare_events(a, b):
    x, y = capture(), capture()
    x["voices.tsv"], y["voices.tsv"] = a, b
    return report(x.__getitem__, y.__getitem__, 4000)


WAIT = b"Q 50 1 10 14 7 6 7 0\n"
READY = b"Q 51 1 10 14 7 6 8 125\nK 51 1 10 14 7 6 8 125\n"
SECOND = b"Q 53 2 10 14 8 7 9 0\n"


class EffectDelays(unittest.TestCase):
    def test_follow_starts_without_counting_new_tail_requests(self):
        data = capture()
        data["step.tsv"] += b"".join(
            (f"{i} {i+1}" + " 0"*16 + "\n").encode() for i in range(4001, 4101))
        data["voices.tsv"] = (WAIT + SECOND.replace(b"53", b"4001")
                              + READY.replace(b"51", b"4050"))
        early, = effects(data.__getitem__, 4100)
        resolved, = effects(data.__getitem__, 4100, follow_starts=True)
        self.assertIsNone(early["delay"])
        self.assertEqual(resolved["started_at"], 4050)

    def test_delay_splits_at_first_check(self):
        a = READY
        b = WAIT + READY.replace(b"6 8", b"6 12").replace(b"51", b"55")
        change, = compare_events(a, b)["changes"]
        self.assertEqual((change["delta"], change["before_check"], change["after_check"]),
                         (4, -1, 5))
        self.assertTrue(change["baseline"]["ready"])
        self.assertFalse(change["trial"]["ready"])
        self.assertEqual(change["trial"]["started_at"], 55)

    def test_matching_counts_can_hide_different_starts(self):
        b = WAIT + SECOND + READY.replace(b"7 6 8", b"8 7 10").replace(b"51", b"54")
        result = compare_events(READY + SECOND, b)
        self.assertEqual(result["lost"], [(14, 1)])
        self.assertEqual(result["restored"], [(14, 2)])
        self.assertFalse(result["changes"])

    def test_refuse_bad_pair_or_unrelated_requests(self):
        for bad in (READY.replace(b"K 51 1 10", b"K 51 1 11"),
                    READY.replace(b" 14 ", b" 13 "), READY.splitlines()[0],
                    READY + WAIT, READY.replace(b"125", b"0")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare_events(READY, bad)
