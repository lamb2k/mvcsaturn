import unittest
from dispatch_window import spans


class DispatchWindowTests(unittest.TestCase):
    def setUp(self):
        self.events = [(1, 7, 227, 5, 16, 0, 10, 40, 0, 9, 0, 14, 0, 0, 100),
                       (2, 8, 232, 8, 18, 0, 12, 48, 0, 10, 0, 2, 0, 0, 104)]
        self.path = [(10, 7, 16, 40, 14, 100), (11, 7, 20, 40, 14, 102),
                     (12, 8, 18, 48, 2, 104)]

    def test_cross_field_and_both_processors(self):
        self.assertEqual(spans(self.events, self.path), {10: self.path})
        for i in (0, 2):
            for col in range(6):
                bad = list(map(list, self.path))
                bad[i][col] ^= 1
                with self.assertRaises(ValueError):
                    spans(self.events, bad)

    def test_hidden_endpoint_on_master_only(self):
        for pc in (16, 18):
            path = list(map(list, self.path))
            path[1][5] = pc
            self.assertIn(10, spans(self.events, path))
            path[1][2] = pc
            with self.assertRaisesRegex(ValueError, "unreported"):
                spans(self.events, path)

    def test_same_address_cannot_identify_both_events(self):
        events = list(map(list, self.events))
        path = list(map(list, self.path))
        events[1][4] = path[-1][2] = events[0][4]
        with self.assertRaisesRegex(ValueError, "indistinguishable"):
            spans(events, path)

    def test_incomplete_or_out_of_order(self):
        for events in ([], self.events[::-1], self.events[:1], self.events*2):
            with self.assertRaises(ValueError):
                spans(events, self.path)
        for path in (self.path[:-1], self.path+[()], self.path[::-1], self.path[::2]):
            with self.assertRaises(ValueError):
                spans(self.events, path)
