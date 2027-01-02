import unittest

from opening_effects import cold, report, select


class OpeningTest(unittest.TestCase):
    def test_first_check_only(self):
        events = [dict(clip=k, update=t, ready=r) for k, t, r in [
            (3, 7, True), (3, 8, False), (1, 10, False), (2, 119, False),
            (0, 120, False)]]
        self.assertEqual(cold(events, 4, {1}, 120), {2: events[3]})
        with self.assertRaises(ValueError):
            cold(events, 3, set(), 120)

    def test_same_bank_and_shared_only(self):
        clips = [(1, 0, 2, 0), (1, 2046, 4, 0), (1, 20480, 2, 0),
                 (2, 0, 2, 0), (1, 14, 6, 0)]
        result = select(clips, [range(5), range(4)])
        self.assertEqual(result, dict(file="SND02.BIN", sector=0, sectors=2,
                                      sample_bytes=6, clips=[0, 1]))

    def test_limits(self):
        clips = [(0, 2, 20480, 0), (1, 4096, 20480, 0)]
        self.assertIsNone(select(clips, [[0], [0]]))
        self.assertIsNone(select(clips, [[0], [1]]))
        self.assertEqual(select(clips, [[0, 1], [1]])["sectors"], 10)
        with self.assertRaises(ValueError):
            select(clips, [[1]])
        with self.assertRaises(ValueError):
            select(clips, [[1], [1]], 11)

    def test_no_test_reuse(self):
        with self.assertRaisesRegex(ValueError, "Repeated"):
            report(None, [("a", 4000), ("b", 4000)], [("./a", 4000)])
