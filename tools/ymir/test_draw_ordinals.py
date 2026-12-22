import unittest

from draw_ordinals import index, CALL, STORE, DONE, PUBLISH


def example():
    rows = []
    def add(field, pc=0, op=0, seed=0, pr=0, r5=0):
        rows.append([len(rows)+1, field, 232, pc, op, pr, r5, 0, 0, seed, 0, 0, 0, 0, 0])
    add(0)
    add(0, CALL, 0x2f86)
    add(0, STORE, 0x65e2, 0, 0x6036e8e)
    add(0, DONE, 0x7140, 176, 0x6036e8e, 176)
    add(0, CALL, 0x2f86, 176)
    add(0, STORE, 0x65e2, 176, 0x6036e8e)
    add(1, seed=(30976 & 0xff00) | 176)
    add(1, DONE, 0x7140, 30976, 0x6036e8e, 30976)
    add(1, PUBLISH, 0x5782, 30976)
    add(2, seed=30976)
    return rows


class DrawTest(unittest.TestCase):
    def test_partial_store(self):
        draws, bounds, pubs = index(example(), 3)
        self.assertEqual(len(draws), 2)
        self.assertEqual(bounds[1], (1, 0, 31152, True))
        self.assertEqual(bounds[2], (2, 0, 30976, False))
        self.assertEqual(pubs, [(1, 0, 2, 30976)])

    def test_reject_corruption(self):
        for i, j in [(0,0), (1,4), (2,5), (3,6), (6,9), (7,9), (8,1), (9,9)]:
            rows = example()
            rows[i][j] ^= 1
            with self.assertRaises(ValueError):
                index(rows, 3)

    def test_closure(self):
        with self.assertRaises(ValueError):
            index(example()[:7], 2)
        with self.assertRaises(ValueError):
            index(example(), 4)
