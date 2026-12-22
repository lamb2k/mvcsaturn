import unittest
from test_fill_replay import initial, event
from lookup_demand import demand


class TestDemand(unittest.TestCase):
    def test_adjacent_and_unread_half(self):
        result = demand(initial(), event(1, 15, 2, 0, 0)+event(0, 0, 0, 0, 2048), 1, 2)
        a,b = result["runs"]
        self.assertEqual(a["keys"], [0, 1])
        self.assertEqual(a["adjacent"], [0])
        self.assertIsNone(b["first"])

    def test_wide(self):
        result = demand(initial(), event(1, 2, 18, 0, 0)+event(0, 0, 0, 0, 2048), 1, 2)
        self.assertTrue(result["runs"][0]["too_wide"])

    def test_unseen(self):
        result = demand(initial(), event(1, 8014, 4, 0, 0), 1, 2)
        self.assertEqual(result["unseen_slots"], list(range(2, 28)))
