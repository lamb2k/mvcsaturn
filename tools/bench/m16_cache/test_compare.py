"""Synthetic tests for the M16 paired log reader."""
import struct
import unittest

import compare


def capture(hit=0):
    header = " ".join(compare.STEP)
    rows = [f"{i} {i + 1}" + " 0" * 16 for i in range(4001)]
    serials = [min(i, 100) if i < 140 else i - 39 for i in range(1, 4002)]
    visible = b"".join(struct.pack("<18I", i, n, *([0] * 16))
                       for i, n in enumerate(serials, 1))
    load = struct.pack(">10I", 1, 60, 2, compare.LOAD, 50, 0, 16, 0, 0, 0)
    result = struct.pack(">10I", 1, 61, 2, 0, 50, 0, 0, 0, hit, 0)
    return {
        "step.tsv": ("\n".join([header] + rows) + "\n").encode(),
        "visible.bin": visible.replace(b"\n", b"\r\n"),
        "ranks.bin": load.ljust(compare.RECORD, b"\0") + result.ljust(compare.RECORD, b"\0"),
        "keep.tsv": b"70 1 load 0 6 0 0 0\n72 1 load 1 6 0 0 0\n",
        "voices.tsv": b"Q 50 1 0 14 0 0 0\nQ 51 1 0 14 0 0 1\nK 53 1 0 14 0 0 3\n",
    }


class Comparison(unittest.TestCase):
    def test_metrics(self):
        result = compare.compare(capture().__getitem__, capture(1).__getitem__)
        base, trial = result["baseline"], result["trial"]
        self.assertEqual((base["data_misses"], trial["data_misses"]), (1, 0))
        self.assertEqual(base["longest_hold"], 40)
        self.assertEqual(base["closed_holds_30"], 1)
        self.assertEqual(base["program_misses"], 1)
        self.assertEqual(base["sound"], dict(requests=1, missing=0, late=1, late_sum=3))

    def test_incomplete_logs(self):
        for key in ("step.tsv", "keep.tsv", "visible.bin", "ranks.bin"):
            with self.subTest(log=key), self.assertRaises(ValueError):
                bad = capture()
                bad[key] = bad[key][:len(bad[key]) // 2]
                compare.compare(capture().__getitem__, bad.__getitem__)

    def test_mismatch(self):
        for change in ("pad", "program", "data"):
            bad = capture()
            if change == "pad":
                rows = bad["step.tsv"].splitlines()
                step = rows[38].split()
                step[9] = b"1"
                rows[38] = b" ".join(step)
                bad["step.tsv"] = b"\n".join(rows)
            elif change == "program":
                bad["keep.tsv"] = bad["keep.tsv"].replace(b" 6 ", b" 7 ")
            else:
                record = bytearray(bad["ranks.bin"])
                struct.pack_into(">I", record, 24, 20)
                bad["ranks.bin"] = bytes(record)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare.compare(capture().__getitem__, bad.__getitem__)


if __name__ == "__main__":
    unittest.main()
