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
    def test_open_hold_is_a_separate_lower_bound(self):
        data = capture()
        visible = b"".join(struct.pack("<18I", i, min(i, 3829), *([0]*16))
                           for i in range(1, 4002))
        data["visible.bin"] = visible.replace(b"\n", b"\r\n")
        with self.assertRaisesRegex(ValueError, "Long open interval"):
            compare.measure(data.__getitem__, 4000)
        stats = compare.measure(data.__getitem__, 4000, report_edges=True)[-1]
        self.assertEqual(stats["open_edges"], [1, 172])
        self.assertEqual(stats["closed_holds_30"], 0)
        self.assertEqual(stats["held_fields_30_minimum"], 172)
        self.assertEqual(stats["longest_observed_minimum"], 172)

    def test_placement_counts_transfers_separately(self):
        a, b = capture(), capture()
        directory = b"1 S read OVL.BIN 0 2 4096 same 01\n"
        read = b"72 S read OVL.BIN 246 6 12288 same 02\n"
        a["ldchk.tsv"] = directory + read + read.replace(b"72 ", b"100 ")
        b["ldchk.tsv"] = directory + read
        a["keep.tsv"] += b"98 1 load 0 14 0 0 0\n100 1 load 1 14 0 0 0\n"
        with self.assertRaisesRegex(ValueError, "program request counts"):
            compare.compare(a.__getitem__, b.__getitem__)
        result = compare.compare(a.__getitem__, b.__getitem__, placement=True)
        change = result["program_changes"]
        self.assertFalse(change["same_request_order"])
        self.assertEqual(change["lookups_by_group"], {14: [1, 0]})
        self.assertEqual(change["reads_by_start_sector"], {246: [2, 1]})
        self.assertEqual(change["completed_reads"], [2, 1])
        for bad in (read, directory, directory + read.replace(b"02", b"03"),
                    directory + read.replace(b"same", b"bad"),
                    directory + read.replace(b"12288", b"2048")):
            b["ldchk.tsv"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare.compare(a.__getitem__, b.__getitem__, placement=True)

    def test_queue_and_start_order(self):
        a, b = capture(), capture()
        queued = b"Q 50 1 0 14 0 0 0\nQ 51 1 0 14 0 0 1\nQ 52 2 0 14 1 1 2\n"
        first, second = b"K 53 1 0 14 0 0 3\n", b"K 53 2 0 14 1 1 3\n"
        a["voices.tsv"] = queued + first + second
        b["voices.tsv"] = queued + second + first
        result = compare.compare(a.__getitem__, b.__getitem__)
        self.assertTrue(result["same_clip_order"])
        self.assertTrue(result["same_sound_schedule"])
        self.assertFalse(result["same_start_order"])
        self.assertEqual(result["different_start_positions"], 2)
        b["voices.tsv"] = queued + second
        self.assertIsNone(compare.compare(a.__getitem__, b.__getitem__)["different_start_positions"])
        # Equal totals can hide a swap between two requests for the same clip.
        a["voices.tsv"] = queued + first
        swapped = compare.compare(a.__getitem__, b.__getitem__)
        self.assertEqual(swapped["lost_starts"], [(14, 1)])
        self.assertEqual(swapped["restored_starts"], [(14, 2)])
        b["voices.tsv"] = (queued + second).replace(b" 14 ", b" 15 ")
        different = compare.compare(a.__getitem__, b.__getitem__)
        self.assertIsNone(different["lost_starts"])
        self.assertIsNone(different["restored_starts"])

    def test_short_recording_is_explicit_and_complete(self):
        a, b = capture(), capture(1)
        for log in (a, b):
            log["step.tsv"] = b"\n".join(log["step.tsv"].splitlines()[:3602])
        result = compare.compare(a.__getitem__, b.__getitem__, 3600)
        self.assertEqual(result["checked_steps"], 3601)
        self.assertEqual(result["baseline"]["elapsed_fields"], 3595)
        self.assertEqual(result["trial"]["fields_after_step_600"], 3000)
        with self.assertRaises(ValueError):
            compare.compare(a.__getitem__, b.__getitem__)
        with self.assertRaises(ValueError):
            compare.compare(a.__getitem__, capture().__getitem__, 3600)
        for log in (a, b):
            log["step.tsv"] = b"\n".join(log["step.tsv"].splitlines()[:-1])
        for last in (3599, 3600):
            with self.assertRaises(ValueError):
                compare.compare(a.__getitem__, b.__getitem__, last)

    def test_metrics(self):
        result = compare.compare(capture().__getitem__, capture(1).__getitem__)
        base, trial = result["baseline"], result["trial"]
        self.assertEqual((base["data_misses"], trial["data_misses"]), (1, 0))
        self.assertEqual(base["longest_hold"], 40)
        self.assertEqual(base["closed_holds_30"], 1)
        self.assertEqual(base["program_misses"], 1)
        self.assertEqual(result["data_changes"]["hits_gained"], 1)
        self.assertEqual(result["data_changes"]["first_change"]["key"], (50, 0, 16))
        self.assertIsNone(result["program_changes"]["first_change"])
        self.assertEqual(base["sound"], dict(requests=1, missing=0, late=1, late_sum=3))

    def test_repeat_history(self):
        a, b, c = (9, 0, 20), (9, 2, 20), (9, 0, 24)
        calls = [(a, False, False), (b, True, True), (b, False, True), (a, False, True),
                 (c, False, True), (c, False, True), (c, False, False)]
        self.assertEqual(compare.miss_counts(calls), (4, 3, 2))

    def test_trade_and_boundary(self):
        before = [(6, False, False), (7, True, True), (6, False, True)]
        after = [(6, True, True), (7, False, True), (6, True, True)]
        self.assertEqual(compare.changes(before, after, "program"), dict(
            hits_gained=1, hits_lost=1, window_shifts=1,
            first_change=dict(index=1, key=7, trial_hit=False)))
        with self.assertRaises(ValueError):
            compare.changes(before, after[:-1], "program")
        with self.assertRaises(ValueError):
            compare.changes(before, [(8, False, False)] + after[1:], "program")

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
            if change != "program":
                a = capture()
                a["ldchk.tsv"] = bad["ldchk.tsv"] = (
                    b"1 S read OVL.BIN 0 2 4096 same 01\n72 S read OVL.BIN 2 1 2048 same 02\n")
                with self.subTest(placement=change), self.assertRaises(ValueError):
                    compare.compare(a.__getitem__, bad.__getitem__, placement=True)


if __name__ == "__main__":
    unittest.main()
