"""Synthetic packed reads and potential early fills."""
import struct
import unittest

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, PUT, RECORD, STEP
from lookahead import exposure, recording, opportunities


def trace_files(actions):
    rows = [" ".join(STEP)] + [f"{i} {i + 1}" + " 0" * 16 for i in range(4001)]
    data = bytearray()
    writes = 0
    for i, (step, action, key) in enumerate(actions, 1):
        load = action in ("miss", "hit", "multi")
        for returning in (False, True):
            row = bytearray(RECORD)
            struct.pack_into(">10I", row, 0, i, step + 1, step + 1,
                             0 if returning else LOAD if load else PUT,
                             key if load else key + 1, 0, 4160 if action == "multi" else 1024,
                             0, int(action in ("hit", "multi")),
                             RAW_PUT if action == "raw" else PACKED_PUT)
            if action == "refresh" or (returning and action in ("fake", "insert")):
                struct.pack_into(">HHI", row, 40 if returning else 48, key + 1, 16, 42)
            if returning and action in ("insert", "raw"):
                writes += 1
            struct.pack_into(">I", row, 1324, writes)
            data.extend(row)
    files = {"step.tsv": ("\n".join(rows) + "\n").encode(), "ranks.bin": bytes(data)}
    return files.__getitem__


def read_trace(actions):
    return recording(trace_files(actions))


def source(step, action="refresh"):
    return [(step, "miss", 20), (step, action, 30),
            (step, "insert", 31), (step, "insert", 20)]


def burst(keys=(10, 11, 12)):
    return [call for i, k in enumerate(keys) for call in
            [(90 + i, "miss", k), (90 + i, "insert", k)]]


class Lookahead(unittest.TestCase):
    def test_source_repeated_before_multi_sector_demand(self):
        read = trace_files(source(6) + source(8) + [(8, "multi", 28)])
        a, b = exposure(read, 20)
        self.assertEqual([a["step"], b["step"]], [6, 8])
        for row in (a, b):
            self.assertEqual(row["neighbours"][30],
                             dict(event="request", step=8, source=None))
            self.assertIsNone(row["neighbours"][31])
        self.assertEqual(exposure(read, 0), [])

    def test_independent_offer_and_request_order_in_same_step(self):
        offer = [(6, "miss", 9), (6, "refresh", 30), (6, "insert", 9)]
        for before in (True, False):
            request = [(6, "hit", 30)]
            actions = source(6) + (request + offer if before else offer + request)
            row, = exposure(trace_files(actions), 20)
            self.assertEqual(row["neighbours"][30], dict(
                step=6, event="request" if before else "offer", source=None if before else 9))

    def test_recurring_bursts_count_recordings_and_keep_all_exposures(self):
        once = source(82) + burst()
        again = source(182) + [(j + 100, op, k) for j, op, k in burst((12, 10, 11))]
        a = read_trace(once + again)
        b = read_trace(once + again + source(300))
        self.assertFalse(opportunities([a, read_trace(once)], recurring=True))
        result, = opportunities([a, b], recurring=True)
        self.assertEqual(result["targets"], [10, 11, 12])
        self.assertEqual(result["recordings"], 2)
        self.assertEqual(result["exposures"], 5)
        self.assertEqual([m["burst"] for m in result["matches"]], [90, 190, 90, 190])
        # A non-voting recording can still depend on the discarded neighbour.
        self.assertFalse(opportunities([a, b, read_trace(source(300, "insert"))], recurring=True))

    def test_repeated_miss_does_not_supply_two_targets(self):
        actions = source(82) + burst((10, 10, 11))
        a = read_trace(actions + [(j + 100, op, k) for j, op, k in actions])
        self.assertFalse(opportunities([a], minimum=1, recurring=True))

    def test_recordings_and_exposures(self):
        a = read_trace(source(6) + burst() + source(200))
        b = read_trace(source(7) + burst())
        result, = opportunities([a, b])
        self.assertEqual(result, dict(
            source=20, targets=[10, 11, 12], recordings=2, exposures=3,
            matches=[dict(input=0, read=6, burst=90), dict(input=1, read=7, burst=90)],
            min_lead=83, max_lead=84, always_refreshed=[30], retain=[31]))
        self.assertFalse(opportunities([a, b], lead=83))
        self.assertFalse(opportunities([a, b], width=2))

    def test_reject_if_even_one_exposure_needs_the_copy(self):
        a = read_trace(source(6) + burst())
        for action in ("insert", "failed"):
            b = read_trace(source(4, action) + source(6) + burst())
            self.assertFalse(opportunities([a, b]))

    def test_track_warmup_and_multi_sector_reads(self):
        for earlier in [(3, "multi", 8), (4, "hit", 11), (5, "miss", 12)]:
            a = read_trace([earlier] + source(6) + burst())
            self.assertFalse(opportunities([a], minimum=1))
        self.assertFalse(opportunities([read_trace(source(6) + burst((10, 30, 12)))], minimum=1))

    def test_raw_blocks_are_not_packed_reads(self):
        a = read_trace(source(6) + [(8, "miss", 1), (8, "raw", 1)] + burst())
        self.assertEqual([b.key for b in a], [20, 10, 11, 12])

    def test_inconsistent_or_truncated_calls(self):
        for actions in (source(6, "fake"), source(6)[:-1], source(6)[1:],
                        source(6)[:-1] + [(6, "raw", 7)]):
            with self.assertRaises(ValueError):
                read_trace(actions)


if __name__ == "__main__":
    unittest.main()
