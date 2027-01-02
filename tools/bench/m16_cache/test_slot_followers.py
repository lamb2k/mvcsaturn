import unittest

from opening_programs import Request
from slot_followers import observe, packed_size


def lookup(group, address, active=0, owner=33, capacity=16384):
    slots = [f"{owner}:65536:1:{active}"] + ["0:0:0:0"]*11
    row = ["60", "7", "load", "0", str(group), str(address), str(capacity)] + ["0"]*9
    return ("\t".join(row + [" ".join(slots), "", "", ""])+"\n").encode()


def call(group, source="disc", step=7):
    return Request(59, 62, step, group, 0, source, ())


class SlotFollowers(unittest.TestCase):
    def test_require_exact_round_trip_and_count_alignment(self):
        self.assertEqual(packed_size(b"x"*2100, lambda b: b), ([2048, 2048], 4104))
        zeros = bytes(2) + bytes([248, 0, 255])*7 + bytes([248, 0, 118])
        self.assertEqual(packed_size(bytes(2048), lambda b: zeros), ([26], 32))
        with self.assertRaisesRegex(ValueError, "Bad sector"):
            packed_size(b"x", lambda b: zeros)

    def test_destinations_and_active_owner(self):
        events = [call(232, "resident"), call(33), call(40)]
        def check(dest, **kw):
            raw = lookup(33, 65536) + lookup(40, dest, **kw)
            row, = observe(events, raw, 33, 40, 10240, 6144, 10240)
            return row
        row = check(81920, active=1)
        self.assertEqual((row["previous"], row["remainder"]), (232, 0))
        self.assertTrue(row["source_active"] and row["separate"])
        self.assertFalse(check(81920, owner=11)["source_present"])
        self.assertFalse(check(81000)["separate"])
        with self.assertRaisesRegex(ValueError, "capacity"):
            check(81920, capacity=10239)

    def test_no_prediction_across_copy_or_update(self):
        raw = lookup(33, 65536) + lookup(40, 81920)
        for other, data in [(call(40, "copy"), raw),
                            (call(40, step=8), lookup(33, 65536) + lookup(40, 81920).replace(b"7\tload", b"8\tload"))]:
            row, = observe([call(33), other], data, 33, 40, 10240, 6144, 10240)
            self.assertFalse(row["followed"])
        with self.assertRaisesRegex(ValueError, "Extra lookup"):
            observe([call(33)], raw, 33, 40, 10240, 6144, 10240)
