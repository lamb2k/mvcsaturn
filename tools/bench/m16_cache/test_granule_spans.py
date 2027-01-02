import unittest

from granule_spans import choose, coverage, crossings, groups


class SpanTest(unittest.TestCase):
    def test_adjacent_boundaries(self):
        data = (b"9 1 key 4094 4 301\n10 2 key 4158 4 301\n"
                b"11 3 key 4220 4 303\n12 3 key 4095 70 303\n")
        edges = crossings(data)
        self.assertEqual(edges, {63, 64})
        linked = groups(edges)
        self.assertEqual(linked, {i: (63, 64, 65) for i in range(63, 66)})
        with self.assertRaises(ValueError):
            crossings(b"1 1 key 4194303 2 0")
        with self.assertRaises(ValueError):
            crossings(b"1 1 key 128 2 0")

    def test_pay_for_unseen_half(self):
        # The crossing was observed, even though the recorded slow reads
        # never needed the second half on its own.
        asks = [(62*64, 4, 17), (4*64, 2, 1), (6*64, 4, 3)]
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {62}, 1), [62, 63])
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {62, 63}, 1), [4, 6])
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {62, 63}, 2), [4, 6])

    def test_page_and_title_guards(self):
        asks = [(63*64+62, 4, 17), (4*64, 2, 1), (6*64, 4, 3), (0x54ff*64, 2, 99)]
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {63, 0x54ff}, 1), [4, 6])
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {63, 0x54ff}, 3), [63, 64])
        with self.assertRaises(ValueError):
            choose([[1, 2]], [1, 2], asks, set(), 2)

    def test_never_move_one_end_of_existing_mapping(self):
        asks = [(3*64, 2, 80), (4*64, 2, 1), (6*64, 4, 3)]
        self.assertEqual(choose([[1, 2]], [1, 2], asks, {2}, 1), [4, 6])
        with self.assertRaises(ValueError):
            choose([[1, 2]], [1, 2], asks[:1], {2}, 1)

    def test_coverage_counts_whole_access(self):
        calls = [(62, 4, 10), (65, 4, 2)]
        self.assertEqual(coverage(calls, {0}, {1}),
                         dict(eligible=2, covered=1, wait_exposure=2, split_edges=1))
        self.assertEqual(coverage(calls, {0}, {0, 1}),
                         dict(eligible=2, covered=2, wait_exposure=12, split_edges=0))
