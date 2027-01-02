import struct
import unittest

from compare import LOAD, PUT, RECORD, STEP
from granule_profile import checked_tables, requests, table


class ProfileTest(unittest.TestCase):
    def setUp(self):
        step = [" ".join(STEP)]
        for i in range(7):
            step.append(" ".join(map(str, [i, i + 10] + [0] * (len(STEP) - 2))))
        self.data = {
            "step.tsv": "\n".join(step).encode(),
            "answers.tsv": b"12 12 3 0 2048 same\n15 16 4 0 1024 same\n",
            "gran67.tsv": (
                b"12 3 fill 1 0 5 2048 22 12 4096 4 30 0 9 1 0 0 0 0 1\n"
                b"15 6 fill 1 32 7 1024 22 15 6152 2 30 0 9 1 0 0 0 0 2\n"
            ),
        }

    def test_pairs(self):
        rows, skipped = requests(self.data.__getitem__, 6)
        self.assertEqual(rows, [(6152, 2, 1)])
        self.assertEqual(skipped, {"opening": 1})

    def test_filter_hits_and_allow_only_a_terminal_store(self):
        def row(index, field, op, sector, size, hit=0):
            return struct.pack(">10I", index, field, 0, op, sector, 0, size, 0, hit, 0).ljust(RECORD, b"\0")
        pair = (row(1, 12, LOAD, 3, 2048) + row(1, 12, 0, 3, 0, 1) +
                row(2, 15, LOAD, 4, 1024) + row(2, 16, 0, 4, 0))
        for tail in (b"", row(3, 16, PUT, 4, 0)):
            self.data["ranks.bin"] = pair + tail
            rows, skipped = requests(self.data.__getitem__, 6, misses_only=True)
            self.assertEqual(rows, [(6152, 2, 1)])
            self.assertEqual(skipped, {"cache_hit": 1})
            spans, _ = requests(self.data.__getitem__, 6, misses_only=True, intervals=True)
            self.assertEqual(spans, [(6152, 2, 15, 16)])
        for tail in (row(3, 16, LOAD, 4, 0), row(3, 15, PUT, 4, 0), row(4, 16, PUT, 4, 0), b"x"):
            self.data["ranks.bin"] = pair + tail
            with self.assertRaises(ValueError):
                requests(self.data.__getitem__, 6, misses_only=True)

    def test_field_cutoff(self):
        rows, skipped = requests(self.data.__getitem__, 6, before=15)
        self.assertEqual(rows, [])
        self.assertEqual(skipped, {"opening": 1, "after_window": 1})

    def test_unattributed(self):
        self.data["gran67.tsv"] = self.data["gran67.tsv"].replace(b"6152", b"6142")
        rows, skipped = requests(self.data.__getitem__, 6)
        self.assertFalse(rows)
        self.assertEqual(skipped["boundary_or_unattributed"], 1)

    def test_rejects_wrong_offset(self):
        self.data["answers.tsv"] = self.data["answers.tsv"].replace(b"4 0", b"4 1024")
        with self.assertRaises(ValueError):
            requests(self.data.__getitem__, 6)

    def test_key_bounds(self):
        raw = struct.pack(">HHIHH", 2, 0, 64, 40, 41).ljust(192, b"\0")
        self.assertEqual(table(raw, 0), [40, 41])
        with self.assertRaises(ValueError):
            table(raw[:-1], 0)

    def test_duplicate_requires_identical_bytes(self):
        raw = struct.pack(">HHIH", 1, 0, 64, 40).ljust(128, b"\0")
        pair = raw.ljust(2048, b"\0") + raw
        self.assertEqual(checked_tables(pair, [0, 1]), [[40], [40]])
        with self.assertRaises(ValueError):
            checked_tables(pair[:-1] + b"x", [0, 1])
