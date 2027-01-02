import unittest

from compare import STEP
from m17_slots import demand, opportunity, prefix, signals, tail


class Slots(unittest.TestCase):
    def test_signal_needs_rising_edge_and_last_available_gauges(self):
        def row(pad, reserve):
            r = ["0"]*len(STEP)
            r[STEP.index("pad")] = pad
            r[STEP.index("p2")] = "100.0.0." + reserve
            return r
        rows = [row("0", "0")]*99 + [row("441", "0"), row("440", "0"),
                                    row("0", "0"), row("440", "2"),
                                    row("0", "0"), row("440", "0")]
        ram = bytearray(2*65536)
        ram[65536+0x3274] = ram[65536+0x3a74] = 2
        self.assertEqual(signals(rows, ram), [104])
        ram[65536+0x3a74] = 1
        self.assertEqual(signals(rows, ram), [])

    def test_window_charges_in_flight_music_and_intervening_io(self):
        spans = [(20, 35, "music", (600, 10)), (58, 70, "program", (384, 5)),
                 (70, 82, "program", (419, 5)), (83, 95, "program", (414, 5))]
        calls = [(40, 33, 0, 57), (40, 40, 0, 70), (40, 39, 0, 83)]
        self.assertEqual(opportunity(30, spans, 0, calls)["available"], 22)
        spans.insert(1, (38, 51, "effect", (1000, 5)))
        self.assertEqual(opportunity(30, spans, 0, calls)["available"], 3)
        self.assertIsNone(opportunity(30, spans, 0, calls[:-1]))
        self.assertIsNone(opportunity(30, spans[:-1], 0, calls))

    def test_slot_tail_rejects_transient_reuse(self):
        def sample(field, group=18, dst=2374896):
            row = [str(field), "1", "load", "0", "11", str(dst)] + ["0"]*10
            return ("\t".join(row + [f"{group}:2277856:123:0"]) + "\n").encode()
        edges = sample(2), sample(10)
        self.assertEqual(tail(b"".join(edges), 5, 10, {18: 32768}), 2)
        for mid in (sample(7, 11), sample(7, dst=2277856)):
            with self.assertRaises(ValueError):
                tail(edges[0]+mid+edges[1], 5, 10, {18: 32768})
        with self.assertRaises(ValueError):
            tail(b"".join(edges), 5, 10, {18: 32769})

    def test_wrapper_must_dispatch_only_group_14(self):
        raw = b"50 50 7 40 4 0\n51 52 8 14 6 1"
        calls = [(7, 14, 0, 52)]
        self.assertEqual(demand(raw, calls)["group14"], [(7, 6)])
        for line in (b"50 50 7 40 4 1", b"51 52 8 14 1 1", b"51 52 8 14 4 0"):
            with self.assertRaises(ValueError):
                demand(line, calls)
        with self.assertRaises(ValueError):
            demand(raw, [])

    def test_control_only_diverges_at_group_14(self):
        first = b"50 50 7 40 4 0\n"
        self.assertIsNone(prefix(first, first)["update"])
        old, new = first + b"51 51 8 14 0 0", first + b"51 51 8 14 6 1"
        self.assertEqual(prefix(old, new), dict(equal=1, update=7, field=51))
        self.assertEqual(demand(old, [(7, 14, 0, 51)], control=True)["group14"], [(7, 0)])
        for bad in (first, new.replace(b"50", b"49"), new.replace(b"8 14", b"9 14")):
            with self.assertRaises(ValueError):
                prefix(old, bad)
