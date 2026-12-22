import unittest
from object_coverage import source, coverage, compare


def fixture():
    lines = []
    for i, h in enumerate([50, 50, 70, 80]):
        lines.extend([f"P {i} {i} 0", f"F {i} {i} 0 1 {h} 0 0 0 0 0 0 0"])
    return lines


class ObjectCoverage(unittest.TestCase):
    def test_boundaries(self):
        states = source(fixture())
        result = coverage(states, [dict(snap=0, plotGF=2), dict(snap=2, plotGF=3)], 1, 3)
        self.assertEqual(result["unique"], 3)
        self.assertEqual(result["snap"]["absent_inside"], 2)
        self.assertEqual(result["snap"]["absent_across_trace"], 1)
        self.assertEqual(result["plotGF"]["sampled_ids"], 2)

    def test_invalid(self):
        rows = fixture()
        for bad in (rows[:-1], rows + rows, rows[:2]+rows[4:], [rows[1].replace(" 1 50", " 1024 50")]):
            with self.assertRaises(ValueError):
                source(bad)
        with self.assertRaises(ValueError):
            coverage(source(rows), [], 0, 5)

    def test_pad_only(self):
        rows = fixture()
        other = source(["P 0 0 1"]+rows[1:])
        diffs = compare(source(rows), other, 0, 3)
        self.assertEqual(diffs["pad"], dict(count=1, first=0))
        self.assertEqual(diffs["objects"]["count"], 0)
