import struct
import unittest
from unittest.mock import patch

from match_prediction import check_inline, filter_stage, location, run, savings, stalls, unused_sectors
from match_prediction import DIRECT, PACKED, VARIANTS, prediction_layout, stage_slots
from stage_transfer import PREDICTIONS, results
from reader_coverage import INLINE, LONG
from sparse_replay import ENTRY, PREFIX, bank


class PredictionTest(unittest.TestCase):
    def test_opening_run_is_contiguous_and_preserves_the_targeted_keys(self):
        original = [1294, 26216, 8283, 9499, 24632, 25266, 46358, 46366, 53273, 55474, 59428, 1]
        self.assertEqual(stage_slots(original, "filter_only"), original)
        targeted = stage_slots(original, "targeted")
        self.assertEqual(set(targeted)-set(original), {11100, 30287})
        opening = stage_slots(original, "opening_run")
        self.assertEqual(len(opening), len(original))
        self.assertTrue({11100, 30287, 1}.issubset(opening))
        source = location([opening], set())
        for k in range(10188, 10196):
            self.assertEqual(source((64*k+62, 4)), "direct")
        with self.assertRaises(ValueError):
            stage_slots(targeted, "opening_run")

    def test_prediction_requires_matching_tables_history_count_and_transfer(self):
        with patch("match_prediction.digest", side_effect=lambda keys: keys[0]):
            for name, (direct, packed) in {**VARIANTS, "predicted": (DIRECT, PACKED)}.items():
                count = 3 if name == "predicted" else 4
                self.assertEqual(prediction_layout([[direct]], [packed], range(count)), name)
                with self.assertRaises(ValueError):
                    prediction_layout([[direct]], [packed], range(7-count))
                with self.assertRaises(ValueError):
                    prediction_layout([[direct]], ["bad"], range(count))
                raw = b"".join(b"%d S read ROMG.BIN %d %d %d same %s\n" % (i, a, n, 2048*n, check)
                               for i, (a, n, check) in enumerate(PREDICTIONS[name]))
                self.assertEqual(results(raw, 0, 2, layout=name), [0, 1, 2])
                for other in PREDICTIONS.keys()-{name}:
                    with self.assertRaises(ValueError):
                        results(raw, 0, 2, layout=other)

    @patch("match_prediction.step_records", return_value=([10, 4000], []))
    def test_inactive_caller_needs_complete_ordinary_and_dispatch_logs(self, _steps):
        def row(step, ret):
            return struct.pack("<12I", step, step, LONG, 0, 0, 3314494, 4, ret, 0, 0, 0, 0)
        dispatch = b"1 161 init 4\n4000 4000 hit 0 3581864 2 100856692 101352348\n"
        first, last = row(1, 10), row(4000, 100854004)
        def check(data=first+last, log=dispatch):
            files = {"sparse85.tsv": log, "consumer84.bin": data, "step.tsv": b""}
            return check_inline(files.__getitem__, 65000)
        self.assertEqual(check(), dict(exercised=False, records=2))
        for data in (first, last, row(1, INLINE)+last, first+row(4000, 10)):
            with self.assertRaises(ValueError):
                check(data)
        with self.assertRaises(ValueError):
            check(log=dispatch.replace(b"3581864", b"3581865"))

    def test_sector_accounting_protects_code_scratch_and_partial_sectors(self):
        pages, _ = bank([(0, 1, bytes(64))], "shared", reserve_pages=21)

        def place(page, offset, size):
            ENTRY.pack_into(pages[0], PREFIX, 0, 1, 1024*page+offset//4, size)
            return unused_sectors(pages)
        self.assertEqual(place(16, 1984, 64), dict(pool=1, arena=7))
        self.assertEqual(place(16, 1988, 64), dict(pool=0, arena=7))
        self.assertEqual(place(17, 0, 64), dict(pool=33, arena=6))
        self.assertEqual(place(20, 1984, 64), dict(pool=33, arena=0))
        with self.assertRaises(ValueError):
            place(20, 1988, 64)

    def test_only_exclusive_whole_samples_can_be_omitted(self):
        tables = {48: [1, 2, 3, 4, 5, 6, 7], 51: [3]}
        empty = (set(), [], [], {})
        control = ({2}, [(128, 2)], [], {})
        other = (set(range(1, 8)), [(64, 1), (128, 1), (192, 1), (319, 2), (384, 1)],
                 [(320, 1), (448, 2)], {})
        last = ({6}, [], [(384, 1)], {})
        result = filter_stage(tables, [control, empty, other, last])
        self.assertEqual(result[2], (set(range(2, 8)), other[1][1:], other[2], {}))
        self.assertEqual([result[0], result[1], result[3]], [control, empty, last])
        self.assertIn(1, other[0])

    def test_direct_priority_and_crossing(self):
        source = location([[1, 2, 3], [3, 4]], {2, 3, 5})
        self.assertEqual(source((127, 2)), "direct")
        # The later registration for 3 breaks contiguity with 2.
        self.assertEqual(source((191, 2)), "packed")
        self.assertEqual(source((255, 2)), "direct")
        self.assertEqual(source((319, 2)), "split")
        self.assertEqual(source((383, 2)), "absent")
        with self.assertRaises(ValueError):
            source((4194303, 2))

    def test_savings_use_remaining_group_and_directory(self):
        # Direct placement of 1 still leaves 0 packed. Moving 32 removes
        # a complete directory entry. Equal savings use ascending key order.
        groups = savings(bytes(12288), {0, 1, 32, 64}, {0}, lambda raw: raw)
        self.assertEqual(groups, [{32}, {64}, {1}])

    def test_only_closed_holds_include_clipped_intersections(self):
        source = location([[2]], {3})
        data = [(128, 2, 5, 18), (192, 1, 20, 50), (320, 2, 60, 92)]
        report = stalls(data, source, [12, 45, 51, 83], 10, 90)
        self.assertEqual(report["miss_fields"], dict(direct=8, packed=30, absent=30))
        self.assertEqual(report["closed_holds"], 2)
        self.assertEqual(report["held_fields"], dict(direct=6, packed=25, absent=23,
                                                     outside_eligible_misses=11))
        with self.assertRaises(ValueError):
            stalls(data[::-1], source, [12, 45], 10, 90)

    def test_check_assists_before_accepting_history(self):
        ram = bytearray(65536)
        ram[0x40d8:0x40dc] = bytes.fromhex("00100038")
        files = {"store_bad.txt": b"", "ram0.bin": ram, "ram.bin": bytes(41*65536)}
        with patch("match_prediction.collect", return_value=1) as collect:
            self.assertEqual(run(files.__getitem__, 2, 3, 39600), 1)
            ram[0x40db] = 40
            with self.assertRaises(ValueError):
                run(files.__getitem__, 2, 3, 39600)
            collect.assert_called_once()
