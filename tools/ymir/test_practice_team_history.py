import unittest

from practice_team_history import compare_teams


A = (0xff3000, 0, 0)
B = (0xff3400, 0, 0)
C = (0xff3800, 0, 0x440)
D = (0xff3c00, 0, 0x220)


class TeamHistoryTests(unittest.TestCase):
    def test_reversed_order_keeps_global_failure(self):
        result = compare_teams([[A, B], [], [C, D]], [[B, A], [C], [D]])
        self.assertEqual(result.overall.first_order, 0)
        self.assertEqual(result.p1.common_reads, 2)
        self.assertEqual(result.p1.shifted_reads, (1,))
        self.assertEqual(result.p2.shifted_reads, ())
        self.assertIsNone(result.p1.take)
        self.assertIsNone(result.p1.replay)

    def test_stop_at_changed_read_and_keep_short_tail(self):
        result = compare_teams([[A, B], [A, D], [C]], [[B], [A, C], [A]])
        self.assertEqual(result.p1.common_reads, 1)
        self.assertEqual(result.p1.shifted_reads, (0,))
        self.assertEqual(result.p1.take, (1, *A))
        self.assertEqual(result.p1.replay, (1, *C))
        self.assertEqual(result.p2.lengths, (2, 1))
        self.assertEqual(result.p2.take, (1, *D))
        self.assertIsNone(result.p2.replay)

    def test_invalid_history_is_not_hidden_by_projection(self):
        with self.assertRaisesRegex(ValueError, "discontinuous"):
            compare_teams([[A, B]], [[B, A, (A[0], 1, 0)]])
