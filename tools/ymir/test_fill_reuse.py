import unittest
from fill_reuse import audit


def row(f, slot, owner=65535):
    owners = [65535]*24
    owners[1] = owner
    return " ".join(map(str, [f, 1, 3, 16, slot, 1024, 24, 2, 0, *owners]))


class TestReuse(unittest.TestCase):
    def test_disjoint_victim(self):
        a,b,c = row(1,0,208),row(2,1),row(3,2)
        self.assertEqual(audit([a,b,c],3)["by_size"], {1024:1})
        for trace in [[row(1,1,208),b,c], [a,b,row(3,2,208)], [row(1,0,192),b,c]]:
            self.assertFalse(audit(trace,3)["immediate_runs"])

    def test_invalid(self):
        for calls, n in [([row(1,0)],2), ([row(1,24)],1), (["1"],1)]:
            with self.assertRaises(ValueError):
                audit(calls,n)
