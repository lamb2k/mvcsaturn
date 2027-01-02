import struct
import unittest

from action_trial import deliveries, verify_fills
from burst_retention import hit_changes
from compare import LOAD, RECORD
from opening_programs import match_transfers
from test_opening_programs import load, record


class ActionTrial(unittest.TestCase):
    def test_follow_cache_hits_beyond_action(self):
        x, y = (845, 310, 1024, 1024), (943, 310, 1024, 1024)
        before, after = [(x, 0), (y, 1)], [(x, 1), (y, 0)]
        self.assertEqual(hit_changes(before, after, 845),
                         dict(requests=2, gained=[x], lost=[y]))
        with self.assertRaisesRegex(ValueError, "Different data"):
            hit_changes(before, after[::-1], 845)
        with self.assertRaisesRegex(ValueError, "before trigger"):
            hit_changes(before, after, 846)

    def test_one_command_two_calls(self):
        head = b"52 S read OVL.BIN 246 19 38912 same 1234\n"
        other = b"54 S read OVL.BIN 1286 9 18432 same 4444\n"
        table = {246: (14, 6), 1286: (209, 9)}
        def decode(raw):
            return deliveries(raw, table, 52, 54, 0x1234)
        trace = (load(50, 14) + record(53, "group", 1, 14)
                 + load(53, 209) + record(54, "group", 1, 209))
        events = match_transfers(trace, decode(head))
        self.assertEqual([e.source for e in events], ["disc", "bundle"])
        for bad in (head+other, head*2, head.replace(b"1234", b"ffff"),
                    head.replace(b"38912", b"12288"), head.replace(b"19", b"6"), b""):
            with self.assertRaises(ValueError):
                decode(bad)

    def test_exact_fill_destination_and_time(self):
        args = (1, 62, 846, LOAD, 310, 1024, 1024, 10000, 0, 0)
        ranks = struct.pack(">10I", *args).ljust(RECORD, b"\0")
        ranks += struct.pack(">10I", 1, 63, 846, 0, 310, 0, 0, 0, 1, 0).ljust(RECORD, b"\0")
        answer = b"62 64 310 1024 1024 same\n"
        data = [(63, 846, 621, 10000)]
        self.assertEqual(verify_fills(ranks, answer, data, 846), [621])
        for bad in (data*2, [(63, 846, 621, 10001)], [(64, 846, 621, 10000)]):
            with self.assertRaises(ValueError):
                verify_fills(ranks, answer, bad, 846)
        with self.assertRaises(ValueError):
            verify_fills(ranks, answer.replace(b"1024", b"0"), data, 846)
