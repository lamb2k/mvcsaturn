import struct
import unittest
from unittest.mock import patch

import program_residency as planner


def candidate(g, cost, first, repeated=0):
    return dict(group=g, bytes=cost, held=first+repeated, repeat_held=repeated)


class ProgramResidencyTest(unittest.TestCase):
    def test_accounting(self):
        events = [dict(duration=13, held=10, repeat=False),
                  dict(duration=16, held=7, repeat=True),
                  dict(duration=12, held=0, repeat=True)]
        self.assertEqual(planner.summarize(events),
                         dict(first=1, repeat=2, first_held=10, repeat_held=7, held=17))
        with self.assertRaises(ValueError):
            planner.summarize([dict(held=8, duration=7, repeat=True)])

    def test_two_smaller_programs_outscore_the_largest(self):
        options = [candidate(10, 100, 12), candidate(11, 52, 7), candidate(12, 48, 8)]
        result = planner.choose(options, 108)
        self.assertEqual((result["groups"], result["bytes"], result["held"]),
                         ([11, 12], 108, 15))
        self.assertEqual(planner.choose(reversed(options), 108), result)

    def test_whole_program_and_single_packet_header(self):
        row = candidate(3, 88, 0, 12)
        self.assertFalse(planner.choose([row], 95)["groups"])
        self.assertEqual(planner.choose([row], 200)["groups"], [3])
        self.assertEqual(planner.choose([candidate(4, 4, 0)], 100)["bytes"], 0)
        self.assertEqual(planner.choose([row], 0)["remaining"], 0)
        with self.assertRaises(ValueError):
            planner.choose([row, row], 200)
        for budget in (-1, planner.LIMIT+1):
            with self.assertRaises(ValueError):
                planner.choose([row], budget)

    def test_repeat_breaks_tie_then_smaller_payload(self):
        rows = [candidate(0, 24, 12), candidate(1, 32, 7, 5), candidate(2, 28, 8, 4)]
        self.assertEqual(planner.choose(rows, 40)["groups"], [1])
        rows[2]["repeat_held"] = 5
        self.assertEqual(planner.choose(rows, 40)["groups"], [2])

    def test_encoded_overhead_and_round_trip(self):
        data = bytes(2400)
        raw = planner.size_of(data, lambda b: b)
        self.assertEqual(raw, dict(raw=2400, bytes=2408, storage="raw"))
        with self.assertRaises(ValueError):
            planner.size_of(bytes(3))
        with patch.object(planner, "packed_size", return_value=([127, 14], 152)):
            packed = planner.size_of(data, lambda b: b)
            self.assertEqual(packed["storage"], "packed")
            self.assertEqual(packed["bytes"], 160)

    def test_delivery_order_and_payload(self):
        ovl = bytes(4096)
        event = [dict(group=0)]
        log = b"17 S read OVL.BIN 1 1 2048 same " + planner.loader_sum(ovl[2048:])
        def check(rows):
            planner.verify_deliveries(rows, range(10, 20), event, ovl, {1: (0, 1)})
        check(log)
        with self.assertRaisesRegex(ValueError, "delivery order"):
            check(b"")
        with self.assertRaisesRegex(ValueError, "Unverified"):
            check(log + b"0")

    def test_recorded_carrier_and_route_checks(self):
        # Stub only the external readers. Verify both packet limits and return counts.
        block = bytes(8192)
        ram = bytearray(65536)
        ram[0x4113] = 3
        struct.pack_into(">4H", ram, 0x40b0, 18, 36, 38, 2)
        struct.pack_into(">2H", ram, 0x40d8, 16, 56)
        trace = {"ram0.bin": ram, "keep.tsv": b"", "step.tsv": b"",
                 "ldchk.tsv": b"11 S read ROMD.BIN 5412 4 8192 same " + planner.loader_sum(block)}
        ovl = bytearray(4096)
        struct.pack_into(">H", ovl, 14, 64)
        events = [dict(group=0, held=8, duration=12, repeat=True)]
        def run():
            return planner.report(ovl, None, block, [], {"a": (trace.__getitem__, [])})
        with (patch.object(planner, "SOURCE", 0),
              patch.object(planner, "carrier"),
              patch.object(planner, "programs", return_value={1: (0, 1)}),
              patch.object(planner, "requirements"),
              patch.object(planner, "step_records", return_value=([10, 13, 15, 16, 17, 18, 19], [])),
              patch.object(planner, "screen", return_value={"first_conflict": {}}) as slot,
              patch.object(planner, "drive_report", return_value={"programs": events})):
            trace["ldchk.tsv"] = trace["ldchk.tsv"].replace(b"5412", b"0", 1)
            trace["ldchk.tsv"] += b"\n19 S read OVL.BIN 1 1 2048 same " + planner.loader_sum(ovl[2048:])
            self.assertEqual(run()["selected"]["repeat_held"], 8)
            slot.return_value = {"first_conflict": {0: (16, 33)}}
            with self.assertRaisesRegex(ValueError, "reclaimed"):
                run()
            trace["ldchk.tsv"] = trace["ldchk.tsv"].replace(b"8192", b"8191", 1)
            with self.assertRaisesRegex(ValueError, "Unverified"):
                run()
            ram[0x4113] = 1
            with self.assertRaisesRegex(ValueError, "matchup"):
                run()


if __name__ == "__main__":
    unittest.main()
