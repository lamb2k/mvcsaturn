import struct
import unittest
from collections import Counter

from clusters import PACKED_PUT
from compare import LOAD, PUT, RECORD
from retain_sector import BASES, SLOTS, check_answers, check_events, choose, span


def calls():
    raw = bytearray(4 * RECORD)
    struct.pack_into(">10I", raw, 0, 1, 99, 4, PUT, 2, 4096, 0, 0, 0, PACKED_PUT)
    struct.pack_into(">10I", raw, RECORD, 1, 100, 4, 0, 2, 0, 0, 0, 0, 0)
    struct.pack_into(">10I", raw, 2*RECORD, 2, 110, 9, LOAD, 1, 3, 2, 128, 0, 0)
    struct.pack_into(">10I", raw, 3*RECORD, 2, 110, 9, 0, 1, 0, 0, 0, 1, 0)
    return raw


class RetainSector(unittest.TestCase):
    def test_rank_and_budget(self):
        source = {k: (1, 0xf001+k) for k in range(15)}
        counts = Counter(source.keys())
        sample = source, counts, Counter({12: 2})
        plan = choose([sample]*3)
        self.assertEqual(list(plan), [12, 0, 1, 2, 3, 4, 5, 6])
        for j, start, sectors in SLOTS:
            cursor = BASES[j]+start
            for tag, addr, home in plan.values():
                if home == j:
                    self.assertEqual(addr, cursor)
                    cursor += span(tag)
            self.assertLessEqual(cursor, BASES[j]+start+2048*sectors)

    def test_require_recurrence_and_consistent_sizes(self):
        a = ({1: (2, 2), 2: (3, 3)}, Counter({1: 10, 2: 1}), Counter())
        b = ({2: (4, 0x1003)}, Counter({2: 1}), Counter())
        self.assertEqual(choose([a, b, b]), {})

    def setUp(self):
        self.plan = {1: (2, 5552, 0)}
        self.log = b"save 100 4 1 1 2 5552 4096 0\nhit 110 9 2 1 2 5552 196610 128\n"
        self.hits = struct.pack(">4I", 2, 1, 128, 2) + b"ab"
        self.image = bytes(2051)+b"ab"

    def test_save_then_hit(self):
        result = check_events(calls(), self.log, self.plan)
        self.assertEqual(result, dict(saved=[1], served=[(8, 1, 3, 2)], passed=0))
        self.assertEqual(check_answers(calls(), self.hits, self.image), 1)

    def test_ordinary_hit(self):
        result = check_events(calls(), self.log.replace(b"hit", b"pass"), self.plan)
        self.assertEqual(result["served"], [])
        self.assertEqual(result["passed"], 1)

    def test_require_exact_events(self):
        for log in (b"", self.log*2, self.log.replace(b"5552", b"5553"),
                    self.log.replace(b"hit", b"save"), self.log.replace(b"save", b"pass")):
            with self.assertRaises(ValueError):
                check_events(calls(), log, self.plan)

    def test_no_phantom_hits(self):
        raw = calls()
        struct.pack_into(">I", raw, 3*RECORD+32, 0)
        with self.assertRaises(ValueError):
            check_events(raw, self.log, self.plan)

    def test_partial_mismatched_or_extra_bytes(self):
        for data in (self.hits[:-1], self.hits+b"c", self.hits[:-1]+b"c", bytes(18)):
            with self.assertRaises(ValueError):
                check_answers(calls(), data, self.image)


if __name__ == "__main__":
    unittest.main()
