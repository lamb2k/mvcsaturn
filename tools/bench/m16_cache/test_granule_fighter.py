import unittest

from granule_fighter import before_stage, check_early, place
from granule_report import check_reads, matched
from compare import STEP


class FighterTest(unittest.TestCase):
    def test_only_displace_later_overwrites(self):
        # Page 1 opens at slot 0. Key 65 is read before the stage appears.
        fighter = [64, 65, 66, 67, 68]
        result, room = place([], fighter, [64, 65, 66, 67], {71, 72}, {65}, {71})
        self.assertEqual((result, room), ([64, 65, 71, 72, 68], 2))
        with self.assertRaises(ValueError):
            place([], fighter, [65, 66, 67], {71}, set(), {71})
        with self.assertRaises(ValueError):
            place([], fighter, [65, 66, 67], {71}, {71}, set())

    def test_skip_late_page_or_chain_that_will_not_fit(self):
        result, room = place([[1]], [2, 3, 4, 64], [2, 4], {7, 8, 9, 65}, set(), {7})
        self.assertEqual((result, room), ([2, 3, 9, 64], 2))
        with self.assertRaises(ValueError):
            place([[1]], [2, 3, 4, 64], [2, 4], {65}, set(), set())

    def test_early_reads(self):
        data = b"1 1 key 127 4 0\n"
        with self.assertRaises(ValueError):
            before_stage(data)
        for table, size in [(63, 159), (18, 413), (38, 2761), (51, 484)]:
            for slot in range(0, size, 384):
                data += f"1 1 enter {table} {slot} {size} 0 0\n".encode()
        self.assertEqual(before_stage(data + b"2 1 key 64 128 0\n"), {1, 2})
        self.assertEqual(check_early(b"1 1 128 64\n", {1}, {3}, 1, 2), 1)
        for bad in (b"", b"1 1 127 2", b"1 1 191 2", b"2 2 128 1", b"3 1 128 1"):
            with self.assertRaises(ValueError):
                check_early(bad, {1}, {3}, 1, 2)

    def test_fighter_addresses(self):
        data = f"123 1 126 4 {0x027bf400 + 5568 + 62}\n".encode()
        result = check_reads(data, [1, 2], [4, 5], 4000, fighter=True)
        self.assertEqual(result["distinct_start_keys"], 1)
        with self.assertRaises(ValueError):
            check_reads(data, [1, 2], [4, 5], 4000)

    def test_exact_fighter_change(self):
        stage = b"S read ROMG.BIN 880 16 32768 same d4cc290ff0356fcd\n"
        fighter = b"S read ROMG.BIN 458 89 182272 same d60c1fff4bacd30e\n"
        log = b"8 " + fighter + b"9 " + stage + b"11 " + fighter + b"12 " + stage
        base = {"ram0.bin": bytes(65536), "ram.bin": bytes(65536), "ldchk.tsv": log}
        trial = dict(base)
        row = [["0", "10"] + ["0"] * (len(STEP) - 2)]
        args = base.__getitem__, trial.__getitem__, row, row
        with self.assertRaises(ValueError):
            matched(*args, fighter=True)
        trial["ldchk.tsv"] = log.replace(b"11 " + fighter, b"11 " + fighter[:-17] + b"8ad21aec29817ef8\n")
        matched(*args, fighter=True)
        trial["ldchk.tsv"] = trial["ldchk.tsv"][:-17] + b"287cada58195f821\n"
        with self.assertRaises(ValueError):
            matched(*args, fighter=True)
