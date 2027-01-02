import unittest

from compare import STEP
from granule_report import check_reads, matched


class FightOnlyTest(unittest.TestCase):
    def setUp(self):
        self.data = {"ldchk.tsv": (b"9 S nwread ROMG.BIN 880 16 32768 same d4cc290ff0356fcd\n"
                                   b"12 S read ROMG.BIN 880 16 32768 same d4cc290ff0356fcd\n"),
                     "ram0.bin": bytes(65536), "ram.bin": bytes(65536)}
        self.trial = dict(self.data)
        self.trial["ldchk.tsv"] = self.data["ldchk.tsv"][:-17] + b"80835d7553ae879b\n"
        self.row = ["0", "10"] + ["0"] * (len(STEP) - 2)

    def check(self, row):
        matched(self.data.__getitem__, self.trial.__getitem__, [self.row], [row])

    def test_only_fight(self):
        self.check(self.row)
        self.trial["ldchk.tsv"] = self.trial["ldchk.tsv"].replace(b"d4cc290ff0356fcd",
                                                                  b"80835d7553ae879b")
        with self.assertRaises(ValueError):
            self.check(self.row)

    def test_profiles_are_distinct(self):
        def check():
            matched(self.data.__getitem__, self.trial.__getitem__, [self.row], [self.row],
                    spans=True)
        with self.assertRaises(ValueError):
            check()
        self.trial["ldchk.tsv"] = self.trial["ldchk.tsv"].replace(b"80835d7553ae879b",
                                                                  b"5570bd3bc36da5c2")
        check()
        with self.assertRaises(ValueError):
            self.check(self.row)

    def test_slot_profile(self):
        args = self.data.__getitem__, self.trial.__getitem__, [self.row], [self.row]
        with self.assertRaises(ValueError):
            matched(*args, slots=True)
        self.trial["ldchk.tsv"] = self.trial["ldchk.tsv"][:-17] + b"287cada58195f821\n"
        matched(*args, slots=True)
        for flags in ({}, dict(spans=True), dict(spans=True, slots=True)):
            with self.assertRaises(ValueError):
                matched(*args, **flags)

    def test_rejects_other_fights(self):
        row = self.row.copy()
        row[STEP.index("hfight")] = "1"
        with self.assertRaises(ValueError):
            self.check(row)
        self.trial["ram.bin"] = bytes(0x3000) + b"x" + bytes(0xcfff)
        with self.assertRaises(ValueError):
            self.check(self.row)

    def test_crossing_keys(self):
        data = f"123 1 126 4 {0x027ebc00 + 1024 + 62}\n".encode()
        result = check_reads(data, [1, 2], [4, 5], 4000)
        self.assertEqual(result["distinct_start_keys"], 1)
        with self.assertRaises(ValueError):
            check_reads(data, [1, 3], [4, 5], 4000)
