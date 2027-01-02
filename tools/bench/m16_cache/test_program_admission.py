import unittest

from program_admission import attempts, audit, candidates, lookups, snapshot


def record(field, step, kind, end, group, hit=0, saves=0, refused=0, copies=""):
    values = [field, step, kind, end, group, 1234, 7996, hit, 0, saves, 0, 0, refused,
              0, 0, 0, "", "7 8 10", copies, ""]
    return ("\t".join(map(str, values))+"\n").encode()


def lookup(field, step, group, hit=0):
    return record(field, step, "load", 0, group)+record(field, step, "load", 1, group, hit)


class ProgramAdmission(unittest.TestCase):
    table = {10: (152, 4), 20: (11, 18)}
    first = b"22 S read OVL.BIN 10 4 8192 same abc\n"
    second = b"42 S read OVL.BIN 10 4 8192 same abc\n"
    extra = b"60 S read OVL.BIN 20 18 36864 same abc\n"
    marked = f"22 2 152 {0x28e550} 0\n43 9 152 {0x28e550} {1 << 24}\n".encode()
    calls = (record(12, 2, "group", 0, 152)+lookup(12, 2, 152)
             + record(32, 9, "group", 0, 152)+lookup(32, 9, 152))
    save = (record(43, 9, "store", 0, 152)
            + record(44, 9, "store", 1, 152, saves=1, copies="152:7996:0:114:0:0"))

    def test_copy_holes_and_overlap(self):
        def check(copies):
            row = record(1, 2, "store", 0, 11, copies=copies)
            return snapshot(row.split(b"\t"))
        self.assertEqual(check("1:7996:8:113:161:0"), ({8}, {1: (8, [7, 10])}))
        for bad in ("1:7996:8:113:113:0", "1:7996:8:113:0:0", "1:7996:8:130:0:0",
                    "1:7996:8:114:0:0 2:4096:0:113:0:0"):
            with self.assertRaises(ValueError):
                check(bad)

    def test_recorded_success_and_refusal(self):
        self.assertEqual(attempts(self.save)[0]["pages"], [7, 8])
        start = record(50, 9, "store", 0, 11)
        refused = record(52, 9, "store", 1, 11, refused=1)
        self.assertFalse(attempts(start+refused)[0]["saved"])
        for raw in (start, refused, start+start, start+record(52, 9, "store", 1, 11)):
            with self.assertRaises(ValueError):
                attempts(raw)

    def test_missing_short_extra_or_late_transfer(self):
        for bad in (b"", self.first*2, self.first.replace(b"8192", b"2048"),
                    self.first.replace(b"22", b"33"), self.first.replace(b"same", b"bad")):
            with self.assertRaises(ValueError):
                lookups(self.calls, bad+self.second, self.table)

    def test_independent_support_and_conflicting_history(self):
        def trace(target=22):
            return [(1, 4, 0, 10), (1, target, 0, 14), (5, 4, 0, 50),
                    (5, target, 0, 55), (6, target, 1, 59)]
        history = trace()
        self.assertEqual(candidates([history, []]), [])
        self.assertEqual(candidates([history, [], trace()]),
                         [dict(skip=4, keep=22, evidence=[(0, 22, 3), (2, 22, 3)])])
        for conflict in (trace(9), history+[(7, 4, 1, 62)], history[:-1],
                         [(0, 22, 0, 1)]+history[:-1],
                         [history[0], (2, 22, 0, 15)]+history[2:]):
            self.assertEqual(candidates([history, trace(), conflict]), [])

    def test_one_override_and_later_source_change(self):
        before = {"keep.tsv": self.calls+self.save+lookup(50, 10, 11),
                  "ldchk.tsv": self.first+self.second+self.extra}
        after = {"keep.tsv": self.calls+lookup(50, 10, 11, 1),
                 "ldchk.tsv": self.first+self.second, "admit231.tsv": self.marked}

        def check():
            return audit(before.__getitem__, after.__getitem__, self.table)
        self.assertEqual(check()["changed"], [dict(update=9, group=11, hit=True)])
        for bad in (self.marked*2, self.marked.replace(b"43 ", b"40 "),
                    self.marked.replace(b"152", b"153"), self.marked.replace(b"16777216", b"0")):
            after["admit231.tsv"] = bad
            with self.assertRaises(ValueError):
                check()
        after["admit231.tsv"] = self.marked
        after["keep.tsv"] += record(54, 10, "group", 0, 11)
        with self.assertRaisesRegex(ValueError, "outer"):
            check()
        after["keep.tsv"] = self.calls+lookup(50, 10, 12, 1)
        with self.assertRaises(ValueError):
            check()
