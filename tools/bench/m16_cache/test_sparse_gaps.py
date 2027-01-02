import struct
import unittest

from compare import LOAD, RECORD, STEP
from sparse_gaps import audit, classify


class GapAuditTest(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(classify({1}, 64, 4), ("covered", set()))
        self.assertEqual(classify({1, 2}, 126, 4), ("covered_split", set()))
        self.assertEqual(classify({1}, 126, 4), ("uncovered", {2}))
        for addr in (-1, 0x5500*64-2, 4194302):
            with self.assertRaises(ValueError):
                classify(set(), addr, 4)

    def sample(self):
        steps = [" ".join(STEP)] + [f"{i} {min(50, i+1)}" + " 0"*16 for i in range(4001)]
        visible = b"".join(struct.pack("<18I", f, int(f>=10)+int(f>=45), *([0]*16))
                           for f in range(1, 51))
        ranks = bytearray(RECORD*2)
        struct.pack_into(">7I", ranks, 0, 1, 9, 9, LOAD, 3, 0, 1024)
        struct.pack_into(">5I", ranks, RECORD, 1, 25, 9, 0, 3)
        return {"step.tsv": "\n".join(steps).encode(),
                "visible.bin": visible.replace(b"\n", b"\r\n"),
                "ranks.bin": ranks, "answers.tsv": b"9 25 3 0 1024 same\n",
                "gran67.tsv": b"9 9 fill 1 0 1 1024 0 9 4158 4 0 0 0 0 0 0 0 0 1\n",
                "ldchk.tsv": b"24 S read ROMD.BIN 800 4 8192 same a\n"}

    def test_overlap_includes_read_started_before_hold(self):
        data = self.sample()
        result = audit(data.__getitem__, 4000, {64}, len)
        self.assertEqual(result["small_misses"], {"uncovered_4": 1})
        self.assertEqual(result["longest"], dict(fields=35, widths={4: 1}, transferred=8192,
                                                 missing_keys=1, with_missing=2))

    def test_reject_ambiguous_match(self):
        data = self.sample()
        for record in (b"", data["ldchk.tsv"]*2, data["ldchk.tsv"].replace(b"8192", b"2048")):
            with self.assertRaises(ValueError):
                audit(dict(data, **{"ldchk.tsv": record}).__getitem__, 4000, {64}, len)
