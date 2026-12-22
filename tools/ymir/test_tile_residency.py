import unittest
from tile_residency import inspect, residency


def service(field, slot):
    return " ".join([str(field)] + ["0"]*12 + [slot] + ["0:0"]*9 + ["0"]*8)


class ResidencyTests(unittest.TestCase):
    def test_stage_absent_and_inflight(self):
        states = residency([service(5, "2:19"), service(6, "1:30"), service(7, "2:30")])
        banks = [(f, f+10, [(80 << 16) | 16, 5 << 16]) for f in states]
        rows = inspect(banks, states, {5: {30}, 6: {19}})
        self.assertEqual(rows[5], dict(references=3, uncovered=2, first=(5, 15)))
        self.assertEqual(rows[6]["references"], 0)
        self.assertEqual(inspect(banks, states, {5: {19, 30}})[5]["uncovered"], 1)

    def test_invalid(self):
        for lines in [["5"], [service(1, "0:0"), service(3, "0:0")], [service(1, "3:0")]]:
            with self.assertRaises(ValueError):
                residency(lines)
        with self.assertRaises(ValueError):
            inspect([(1, 1, [])], {}, {1: set()})
