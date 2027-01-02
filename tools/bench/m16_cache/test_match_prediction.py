import unittest
from unittest.mock import patch

from match_prediction import location, run, savings, stalls


class PredictionTest(unittest.TestCase):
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
