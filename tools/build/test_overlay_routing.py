import unittest
from copy import deepcopy

from overlay_routing import plan_order


def group(*keys):
    return dict(funcs=list(keys), offs=list(range(0, len(keys)*4, 4)), obj=len(keys)*4)


class TestRouting(unittest.TestCase):
    def test_cross_cluster(self):
        source = [group(*range(0, 252, 2)), group(*range(252, 262, 2)), group(262)]
        dest = [group(*range(4, 252, 2)), group(*range(252, 262, 2)), group(262, 0, 2)]
        saved = deepcopy((source, dest))
        result, changes = plan_order(source, dest)
        self.assertEqual(len(changes), 6)
        self.assertEqual(changes[0], (0, 129))
        self.assertEqual(changes[2], (1, 130))
        self.assertEqual(result[2]["funcs"], [0, 2, 262])
        self.assertEqual(result[2]["offs"], [4, 8, 0])
        self.assertEqual(result[1]["funcs"], [258, 260, 252, 254, 256])
        self.assertEqual(result[0]["funcs"][:2], [248, 250])
        self.assertEqual((source, dest), saved)

    def test_order_and_offsets(self):
        result, changes = plan_order([group(0, 2), group()], [group(2, 0), group()])
        self.assertEqual(changes, {})
        self.assertEqual(result[0]["offs"], [4, 0])

    def test_opaque_dispatch_id(self):
        result, changes = plan_order([group(1, 2)], [group(2, 1)])
        self.assertEqual(result[0]["funcs"], [1, 2])
        self.assertEqual(changes, {})

    def test_reject(self):
        a = [group(0, 2)]
        for b in ([group(0)], [group(0, 0)], [group(0, 2), group()],
                  [group(0, 1)], [dict(group(0, 2), type="hot")],
                  [dict(group(0, 2), offs=[0])], [dict(group(0, 2), offs=[0, 3])],
                  [dict(group(0, 2), obj=4)]):
            with self.subTest(b=b), self.assertRaises(ValueError):
                plan_order(a, b)


if __name__ == "__main__":
    unittest.main()
