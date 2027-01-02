import unittest
from collections import Counter
from fight_budget import compact, decode, footprint, sizes, tally


FILES = [(10, 20, "OVL.BIN"), (20, 31, "ROMD.BIN"), (50, 60, "MUS02.BIN"),
         (70, 75, "SND00.BIN"), (75, 80, "MX02.BIN"), (80, 90, "NEW.BIN")]


class BudgetTest(unittest.TestCase):
    def test_compact_counts_overlapping_and_multisector_loads(self):
        loads = [(0, 0, 4160), (1, 10, 60), (2, 128, 1)]
        self.assertEqual(compact(loads, bytes(6144), bytes),
                         dict(requests=3, sectors=3, packed_bytes=16+36+4096+132))
        with self.assertRaises(ValueError):
            compact(loads, bytes(4096), bytes)

    def test_validate_packer(self):
        self.assertEqual(decode(b"raw", 3), b"raw")
        self.assertEqual(decode(b"\0a\x88\0", 5), b"aaaaa")
        self.assertEqual(decode(b"\0a\xf8\0\1", 20), b"a"*20)
        with self.assertRaises(ValueError):
            compact([(0, 0, 5)], bytes(2048), lambda _: b"\0a\x88\0")
        for bad in (b"\1", b"\x80", b"\x80\0", b"\0a\xf8\0"):
            with self.assertRaises(ValueError):
                decode(bad, 12)

    def test_all_commands_including_cut_and_zero_duration(self):
        rows = [(1, 5, "first_program", (10, 1)), (5, 8, "cut_data", (22, 4)),
                (9, 9, "music", (50, 1)), (10, 11, "effects", (70, 1)),
                (11, 11, "other_file", (75, 1)), (12, 14, "other_file", (80, 1)),
                (14, 15, "first_program", (11, 2))]
        result = tally(rows, FILES, 6, 14)
        self.assertEqual(result["commands"], 5)
        self.assertEqual(result["carry_in"], {"data": 1})
        self.assertEqual(result["cuts"], {"data": 1})
        self.assertEqual(set(result["by_file_type"]), {"data", "music", "effects", "graphics", "other"})
        self.assertEqual(tally(rows, FILES, 8, 9)["commands"], 0)

    def test_deduplicate_by_file_and_sector(self):
        log = (b"5 S read SND00.BIN 0 2 4096 same 1\n"
               b"6 S read SND00.BIN 1 2 2900 same 2\n"
               b"7 S read MUS02.BIN 0 3 6144 same 3\n")
        repeats = Counter()
        self.assertEqual(sizes(footprint(log, FILES, 5, 8, repeats)), {"effects": 6, "music": 6})
        self.assertEqual(repeats, {"effects": 1})
        self.assertEqual(sizes(footprint(log, FILES, 6, 7)), {"effects": 4})
        for invalid in (log.replace(b"same", b"wrong"), log.replace(b"2900", b"9000"),
                        log.replace(b"1 2 2900", b"4 2 2900")):
            with self.assertRaises(ValueError):
                footprint(invalid, FILES, 5, 8)
