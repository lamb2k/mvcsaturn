import unittest
from collections import Counter

from action_window import forecast


def run(pad, keys, cap=42992):
    return dict(pads=pad, update=845, capacity=cap, program_bytes=15*2048, misses=Counter(keys))


class ActionWindow(unittest.TestCase):
    def test_vote_once_per_input_and_keep_exact_offsets(self):
        keys = [(k, 1024, 1024) for k in range(8)]
        training = [run(1, keys + keys), run(2, keys[:7]), run(3, keys[:6])]
        target = run(4, keys[:6] + [keys[0], (6, 0, 1024)])
        result = forecast(training, target)
        self.assertEqual(result["ranges"], [(*k, 3) for k in keys[:6]] + [(*keys[6], 2)])
        self.assertEqual((result["covered"], result["unused"]), (7, 1))
        self.assertEqual((result["sectors"], result["minimum_free"]), (19, 4080))

    def test_reject_duplicate_input_invalid_sector_and_overflow(self):
        keys = [(310, 1024, 1024)]
        training = [run(i, keys) for i in range(3)]
        with self.assertRaisesRegex(ValueError, "distinct inputs"):
            forecast(training, training[0])
        with self.assertRaisesRegex(ValueError, "slot"):
            forecast(training, run(4, keys, 32767))
        with self.assertRaisesRegex(ValueError, "ranges"):
            forecast([run(i, [(3840, 0, 1024)]) for i in range(3)], run(4, keys))
