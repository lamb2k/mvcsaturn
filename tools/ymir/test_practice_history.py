import unittest

from practice_history import compare_histories

A = (0xff3000, 0, 32)
B = (0xff3400, 0, 0)
C = (0xff3000, 32, 0)
TAG = (0xff3800, 0, 0x440)


class HistoryTests(unittest.TestCase):
    def test_two_neutral_delivery_shifts_preserve_both_histories(self):
        # Both teams skip the same two deliveries during playback.
        neutral = [(0xff3000, 0, 0), (0xff3400, 0, 0)]
        take = [neutral, [], neutral, neutral, []]
        replay = [[], neutral, neutral, [], neutral]
        comparison = compare_histories(take, replay)
        self.assertEqual(comparison.lengths, (6, 6))
        self.assertIsNone(comparison.first_order)
        self.assertIsNone(comparison.first_history)
        self.assertEqual(comparison.shifted_reads, (0, 1, 4, 5))
        self.assertFalse(compare_histories(take, take).shifted_reads)

    def test_shift_across_empty_sample_and_tag(self):
        result = compare_histories([[A, B], [], [TAG, C]], [[A], [B, TAG], [C]])
        self.assertIsNone(result.first_order)
        self.assertIsNone(result.first_history)
        self.assertEqual(result.shifted_reads, (1, 2))

    def test_side_order_and_truncation(self):
        result = compare_histories([[A, B]], [[B, A]])
        self.assertEqual((result.first_order, result.first_history), (0, 0))
        result = compare_histories([[A, B, C]], [[A, B]])
        self.assertEqual((result.first_order, result.first_history), (2, 2))

    def test_initial_previous_and_current(self):
        for word in [(A[0], 1, 32), (A[0], 0, 0)]:
            result = compare_histories([[A, B], []], [[], [word, B]])
            self.assertIsNone(result.first_order)
            self.assertEqual(result.first_history, 0)
            self.assertFalse(result.shifted_reads)

    def test_invalid(self):
        for bad in [[], [[], []], [[A]], [[A, B, A]], [[A, B, (0, 0, 0)]],
                    [[A, B, (A[0], 32, 128)]], [[A, B, (B[0], False, 0)]]]:
            with self.assertRaises(ValueError):
                compare_histories([[A, B]], bad)
