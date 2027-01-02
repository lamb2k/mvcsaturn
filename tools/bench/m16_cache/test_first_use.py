import unittest

from first_use import exposure, keys


class TestFirstUse(unittest.TestCase):
    def test_joint_omission(self):
        skipped, risk = exposure([
            (1, 20, [1, 2, 3, 4, 21]),
            (2, 21, [1, 3]),
            (3, 40, [2]),
            (4, None, range(1, 4)),
            (5, 20, [4]),
            (6, None, [1, 2, 3, 4, 21]),
        ], {20, 21})
        self.assertEqual(skipped, {20, 21})
        self.assertEqual(risk, {1: 1, 3: 1})

    def test_host_lists(self):
        small, large = keys("first_use.txt"), keys("first_use_neighbours.txt")
        self.assertTrue(small < large)
        self.assertEqual((len(small), len(large)), (18, 44))
