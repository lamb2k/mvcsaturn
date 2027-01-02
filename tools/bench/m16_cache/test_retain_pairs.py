import struct
import unittest

from clusters import PACKED_PUT
from compare import LOAD, PUT, RECORD
from retain_pairs import Fill, costs, optimize, trace


class PairTest(unittest.TestCase):
    def setUp(self):
        self.route = [Fill(1, 0, {1: 2, 2: 3}), Fill(1, 15, {1: 2, 2: 3}, [(15, 2, True)])]
        self.plan = {1: (2, 1024, 0)}

    def test_exposed_neighbour(self):
        self.assertEqual(costs(self.route, self.plan), ([(15, 1)], [(15, 1, 15, 2)]))

    def test_bundle(self):
        revised = optimize([self.route]*3, self.plan)
        self.assertEqual(set(revised), {1, 2})
        self.assertEqual(costs(self.route, revised), ([(15, 1)], []))

    def test_omission_cannot_teach(self):
        self.route[0].offers.pop(2)
        self.route.append(Fill(2, 29, {2: 3}))
        self.plan[2] = (3, 2048, 0)
        self.assertEqual(costs(self.route, self.plan), ([(15, 1)], [(15, 1, 15, 2)]))

    def test_multi_sector_not_served(self):
        self.route[1].users = [(15, 2, False), (16, 2, False)]
        self.plan[2] = (3, 2048, 0)
        self.assertEqual(costs(self.route, self.plan)[1], [(15, 1, 15, 2)])

    def test_original_insertions_only(self):
        raw = bytearray()
        def add(op, arg, result, delta):
            i = len(raw)//(2*RECORD)+1
            pair = bytearray(2*RECORD)
            struct.pack_into(">10I", pair, 0, i, 10, 3, op, arg, 0, 2, 0, 0, PACKED_PUT)
            struct.pack_into(">10I", pair, RECORD, i, 10, 3, 0, arg, 0, 0, 0, result, 0)
            struct.pack_into(">I", pair, RECORD+1324, delta)
            raw.extend(pair)
        add(LOAD, 1, 0, 0)
        add(PUT, 3, 0, 1)
        add(PUT, 4, 0, 0)
        add(PUT, 2, 0, 1)
        add(LOAD, 2, 1, 0)
        add(LOAD, 3, 1, 0)
        self.assertEqual(trace(raw, 11), [Fill(1, 2, {1: 2, 2: 3, 3: 4}, [(2, 2, True)])])
        self.assertTrue(trace(raw, 11)[0].other_window)
        self.assertEqual(trace(raw, 11, start=11), [])
        with self.assertRaises(ValueError):
            trace(raw[:4*RECORD], 11)


if __name__ == "__main__":
    unittest.main()
