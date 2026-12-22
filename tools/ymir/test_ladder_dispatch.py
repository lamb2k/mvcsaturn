import unittest

from ladder_dispatch import repeated_case


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.match = dict(result="matched_prefix_and_progress", stop=20, stage=2,
                          wins=3, fields=[22, 24])
        self.identity = dict(base=0x1000, stage=2, won=3, index=6, helper=32,
                             a6=0xff44ba, held=1, sequence=4, frameptr=6)
        self.lookup = (2, 1, {"r0": 340})
        self.steps = [(4 + 2*i, 7 + i, {"r1": i}) for i in range(5)]

    def block(self, field, value):
        return [dict(self.identity, field=field, op=op, pc=0x1000+off, r4=value, **regs)
                for off, op, regs in [self.lookup, *self.steps]]

    def check(self, rows):
        return repeated_case(self.match, {"field": 20}, self.identity, rows,
                             self.lookup, self.steps)

    def test_multiple_calls_in_one_field(self):
        prefix = [dict(self.block(19, 2)[0], index=2)]
        rows = prefix + self.block(20, 1) + self.block(20, 2) + self.block(23, 3)
        self.assertEqual(self.check(rows), dict(first=20, last=23, calls=3))

    def test_reject_bad_later_call(self):
        first = self.block(20, 1)
        second = self.block(21, 2)
        for i in range(6):
            for key in (*self.identity, "op", "pc", "r1" if i else "r0"):
                bad = second.copy()
                bad[i] = dict(second[i], **{key: second[i][key] ^ 1})
                with self.subTest(i=i, key=key), self.assertRaises(ValueError):
                    self.check(first + bad)

    def test_missing_extra_and_ambiguous(self):
        first = self.block(20, 1)
        second = self.block(21, 2)
        for invalid in ([], first[1:], first + first, second, first + second[:-1],
                        second + first, first + second[1:], first[:-1] + second,
                        [dict(first[2], index=2)] + first,
                        first + second[:-1] + [dict(second[-1], field=23)]):
            with self.assertRaises(ValueError):
                self.check(invalid)
        self.match["result"] = "incomplete"
        with self.assertRaises(ValueError):
            self.check(first)
