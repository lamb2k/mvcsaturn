import struct
import unittest
from unittest.mock import patch

from granule_budget import FULL, preloaded, reads, room, supplement, unit, whole_loads


class GranuleBudgetTest(unittest.TestCase):
    def test_piece_needs_next_key(self):
        calls = [(3, 0, 4160), (4, 1024, 1024)]
        data = bytes(12352)
        self.assertEqual(whole_loads(calls, set(range(64, 128)), data), dict(total=2, complete=1))
        self.assertEqual(whole_loads(calls, set(range(64, 129)), data), dict(total=2, complete=2))
        with self.assertRaises(ValueError):
            whole_loads([(5, 0, 1024)], set(), data)
        with self.assertRaises(ValueError):
            whole_loads(calls, set(), data[:-1]+b"x")

    def test_first_access_and_crossing(self):
        trace = (b"10 1 key 63 2 400\n10 1 key 2 2 400\n"
                 b"13 5 key 4095 4 410\n15 7 key 8704 1 421\n")
        self.assertEqual(reads(trace, 15), {0, 1, 63, 64})

    def test_fail_closed(self):
        for trace in (b"1 1 key 0 65 10", b"2 3 key 4194303 2 5", b"1 1 key 1 0 2",
                      b"1 1 key 2 1", b"2 2 key 0 1 5\n1 3 key 4 2 5", b"1 1 fill"):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                reads(trace, 10)

    def test_skip_tail_and_check_preload(self):
        data = bytes(4096) + bytes([1])*2048 + bytes([2])*64
        self.assertEqual(unit(data, 64), bytes([2])*64)
        header = struct.pack(">HHIHH", 2, 0, 64, 63, 64).ljust(64, b"\0")
        blob = header + bytes(64) + bytes([2])*64
        self.assertEqual(preloaded(blob, data, (0,)), {63, 64})
        with self.assertRaises(ValueError):
            preloaded(blob, data[:-1]+b"\0", (0,))
        with self.assertRaises(ValueError):
            unit(data, 65)

    def test_two_level_directory_and_full_page(self):
        data = bytes(range(256))*3700
        keys = set(range(32)) | {32*i+31 for i in range(1, 301)}
        result = supplement(data, keys, lambda x: x)
        self.assertEqual(result["groups"], 301)
        self.assertEqual(result["raw_bytes"], len(keys)*64)
        self.assertEqual(result["allocated_bytes"], 8*4096)
        self.assertEqual(result["occupied_bytes"], 528 + 301*12 + len(keys)*64)

    def test_sparse_compressed(self):
        # One literal zero and 127 further bytes at distance one.
        packed = bytes([0, 0, 248, 0, 109])
        result = supplement(bytes(2048), {0, 31}, lambda raw: packed)
        self.assertEqual(result["occupied_bytes"], 528+12+8)
        self.assertEqual(result["allocated_bytes"], 8192)
        with self.assertRaises(ValueError):
            supplement(bytes(2048), {0, 31}, lambda raw: bytes([0, 1])+packed[2:])

    @patch("granule_budget.step_records", return_value=(range(4001), None))
    @patch("granule_budget.history")
    def test_intersection_removes_partial_pages(self, history, steps):
        history.side_effect = [[(0, {1: FULL, 2: FULL, 3: FULL}), (50, {1: FULL, 3: FULL})],
                               [(0, {1: FULL, 2: FULL, 3: FULL-1})]]
        self.assertEqual(room([(lambda f: b"", 4000)]*2), [1])
        self.assertEqual(history.call_args.args[1:], (0, 3999))
