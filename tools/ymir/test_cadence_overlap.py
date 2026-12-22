import unittest
from cadence_overlap import summarize


T = ["field tick pic req cad", "7 3 2 1 0", "8 3 2 0 0", "9 5 2 1 0", "10 6 3 0 0"]
C = [f"{i} " + "0 " * 9 + str(int(i < 9)) + " 0" * 13 for i in range(7, 11)]


class CadenceOverlapTest(unittest.TestCase):
    def test_start_mode_and_request(self):
        result = summarize(T, C, 3)
        self.assertEqual(result["switches"], [{"field": 9, "from": "30"}])
        self.assertEqual(result["modes"]["30"], dict(fields=2, repeat_request_no_tick=1,
                                                      repeat_no_request_tick=1))
        self.assertEqual(result["modes"]["60"], dict(fields=1, requests_to_show=1))
        self.assertEqual(summarize(T, C, 1)["start"], 9)

    def test_observed_changes_are_independent(self):
        t = [row + " " + extra for row, extra in zip(T, ["bank spriteHash", "0 7", "1 7", "1 8", "1 8"])]
        result = summarize(t, C, 3)["modes"]
        self.assertEqual(result["30"]["bank_switches"], 1)
        self.assertEqual(result["30"]["sprite_changes"], 1)
        self.assertEqual(result["60"]["requests_to_show"], 1)
        self.assertEqual(result["60"]["bank_switches"], 0)

    def test_wait_overlap(self):
        t = [row+" "+x for row, x in zip(T, ["pixels", "aa", "bb", "bb", "bb"])]
        w = [dict(start=i, end=i+1, ticks={"fill": 3 if i == 7 else 0}, elapsed=8)
             for i in range(7, 10)]
        modes = summarize(t, C, 3, wait_windows=w)["modes"]
        self.assertEqual(modes["30"]["changed_wait_no_tick"], 1)
        self.assertEqual(modes["30"]["held_no_wait_catchup"], 1)
        self.assertEqual(modes["60"]["held_no_wait_tick"], 1)
        for bad in (w[1:], w[::-1], [dict(w[0], elapsed=2), *w[1:]]):
            with self.assertRaises(ValueError):
                summarize(t, C, 3, wait_windows=bad)

    def test_invalid(self):
        for t, c in [(T, C[:-1]), (T, C+C), (T, ["7"]+C[1:]), (T[:-1], C),
                     (T[:-1]+["10 6 4 0 0"], C), (T[:-1]+["9 6 3 0 0"], C)]:
            with self.assertRaises(ValueError):
                summarize(t, c, 3)
