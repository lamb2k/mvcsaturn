import unittest

from recurring_fills import check_training, gaps, history, replacements, select
from stage_transfer import FOLLOW, RECURRING, SLICES, results


class RepeatTest(unittest.TestCase):
    def test_reject_other_stage_or_partner(self):
        raw = bytearray(65536)
        raw[0x40b1:0x40b9:2] = bytes([18, 36, 38, 40])
        for stage, partner in ((0, 40), (3, 2)):
            raw[0x4113], raw[0x40b7] = stage, partner
            with self.assertRaisesRegex(ValueError, "selection matchup"):
                history({"ram0.bin": raw}.__getitem__, set(), 3948)

    def test_training_requires_exact_pad_stream(self):
        from compare import STEP
        raw = " ".join(STEP) + "\n"
        raw += "".join(f"{i} 1" + " 0"*(len(STEP)-2) + "\n" for i in range(4001))
        with self.assertRaisesRegex(ValueError, "training input"):
            check_training([{"step.tsv": raw.encode()}.__getitem__]*3)

    def test_needs_two_recordings(self):
        row = ({10}, [(7, 0, 16, {10})] * 5)
        self.assertFalse(select([row, (set(), [])]))
        self.assertEqual(select([row, row]), {10})

    def test_non_triggering_gap_in_another_recording(self):
        row = ({10}, [(7, 0, 16, {10})])
        self.assertFalse(select([row, row, ({14}, [])]))
        self.assertEqual(select([row, row, ({16}, [])]), {10})

    def test_split_and_unused_bytes(self):
        self.assertEqual(gaps(62, 4, {0}), {1})
        self.assertEqual(gaps(62, 2, set()), {0})
        self.assertEqual(gaps(63, 64, set()), {0, 1})
        for address, size in ((4194303, 2), (1, 65), (1, 0), (-1, 4)):
            with self.assertRaises(ValueError):
                gaps(address, size, set())
        left = ({15, 16}, [(7, 0, 16, {15, 16})])
        self.assertFalse(select([left, ({15}, [(7, 0, 16, {15})])]))
        self.assertEqual(select([left, left]), {15, 16})

    def test_both_halves_of_sector(self):
        a = ({1, 18}, [(7, 0, 16, {1}), (7, 16, 16, {18})])
        b = ({1}, [(7, 0, 16, {1})])
        self.assertFalse(select([a, b]))
        with self.assertRaises(ValueError):
            select([(set(), [(7, 0, 16, {1})])])

    def test_follow_on_within_selected_window_only(self):
        row = ({15}, [(7, 0, 16, {15})])
        self.assertEqual(select([row, row], {7, 8, 15, 16}), {7, 8, 15})
        self.assertFalse(select([row, (set(), [])], {8, 15}))

    def test_replacements_must_be_entirely_disposable(self):
        blocks = [(0, 3, b"a"), (1, 7, b"b"), (2, 12, b"ccc"), (3, 5, b"dd")]
        allowed = {1, 32, 33, 34, 66, 67, 96, 98}
        self.assertEqual(replacements(blocks, allowed), [
            (3, {96, 98}), (2, {66, 67}), (1, {32, 33, 34})])

    def test_no_mixed_delivery(self):
        def trace(parts):
            return b"".join(f"{i} S read ROMG.BIN {a} {n} {n*2048} same ".encode()+value+b"\n"
                            for i, (a, n, value) in enumerate(parts))
        self.assertEqual(results(trace(RECURRING), 0, 2, layout="recurring"), [0, 1, 2])
        self.assertEqual(results(trace(FOLLOW), 0, 2, layout="follow"), [0, 1, 2])
        with self.assertRaises(ValueError):
            results(trace(RECURRING), 0, 2)
        with self.assertRaises(ValueError):
            results(trace(SLICES), 0, 2, layout="recurring")
        with self.assertRaises(ValueError):
            results(trace(RECURRING[:2]+SLICES[2:]), 0, 2, layout=None)
