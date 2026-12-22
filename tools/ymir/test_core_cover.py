import struct
import unittest

from core_cover import choose, keys, metrics, verify_live_core
from test_fill_replay import initial, event, BASE


class CoreCoverageTests(unittest.TestCase):
    empty = bytes(524288)
    fill = event(0, 0, 0, 0, 2048)

    def project(self, trace, budget=1, seed=None):
        return choose([(initial(), trace)], self.empty,
                      self.empty if seed is None else seed, budget)

    def test_live_permissions_and_overrides(self):
        mask = b"\xff"*8 + self.empty[8:-8] + b"\xff"*8
        bitmap = struct.pack("<I", 1 << 24) + bytes(8184) + struct.pack("<I", 128)
        a, b = (struct.pack("<II", field, 0) + bitmap for field in (30, 31))
        hot = ["30 0", "31 0"]
        verify_live_core(a+b, hot, mask, 30, 31)
        for raw, flags in [(a, hot), (a+a, hot), (a+b, hot[:1]), (a+b, hot+["32 0"]),
                           (a+b, ["30 1", "31 0"]), (a+b, hot[::-1]),
                           (a+b, ["30 0", "31 0 0"]),
                           (a+b[:4]+b"\1"+b[5:], hot), (a+b[:8]+bytes(8192), hot)]:
            with self.assertRaises(ValueError):
                verify_live_core(raw, flags, mask, 30, 31)
        with self.assertRaisesRegex(ValueError, "wrong live permissions at field 30"):
            verify_live_core(a+b, hot, self.empty, 30, 31)

    def test_full_timed_window(self):
        from core_cover import verify_capture
        from test_field_gaps import samples
        raw = b"".join(struct.pack("<II", f, 0) + bytes(8192) for f in range(1, 62))
        hot = [f"{f} 0" for f in range(1, 62)]
        rows = samples()
        verify_capture(rows, raw, hot, self.empty, 60)
        for timed, count in [(rows + [rows[-1]], 60), (rows[:-1], 60), (rows, 1500)]:
            with self.assertRaises(ValueError):
                verify_capture(timed, raw, hot, self.empty, count)

    def test_two_units_needed_at_boundary(self):
        trace = event(1, 62, 4, 0, 0) + self.fill
        self.assertEqual(self.project(trace), self.empty)
        self.assertEqual(keys(self.project(trace, 2)), {0, 1})
        seed = b"\xff"*8 + self.empty[8:]
        self.assertEqual(self.project(trace, 1, seed), seed)
        self.assertEqual(keys(self.project(trace, 2, seed)), {0, 1})
        with self.assertRaisesRegex(ValueError, "budget"):
            self.project(trace, 0, seed)

    def test_bus_alias_keeps_view_and_crossing(self):
        for address in (62, 0x100003e, 0xff00003e):
            trace = event(1, address, 4, 0, 0) + self.fill
            self.assertEqual(keys(self.project(trace, 2)), {0, 1})
        for address in (0x40003e, 0xff80003e):
            with self.assertRaisesRegex(ValueError, "outside program"):
                self.project(event(1, address, 4, 0, 0) + self.fill, 2)
        with self.assertRaisesRegex(ValueError, "unsupported edge"):
            self.project(event(1, 0x13ffffe, 4, 0, 0), 2)

    def test_relocated_miss_earns_no_credit(self):
        trace = event(1, 0, 1, 0, 0) + self.fill
        trace += event(1, 64, 1, 0, BASE+2 | ((BASE+3) << 16))
        self.assertEqual(self.project(trace), self.empty)

    def test_control_must_reproduce_and_piece_must_stay(self):
        with self.assertRaisesRegex(ValueError, "missing fill"):
            self.project(event(1, 0, 1, 0, 0))
        self.assertEqual(self.project(event(1, 4094, 4, 0, 0), 2), self.empty)

    def test_peaks_use_game_counts_and_exclude_end(self):
        calls = [(f, g, 0, 0, 0, 1024) for f, g in enumerate((5, 5, 12, 13, 65))]
        self.assertEqual(metrics(calls), (5, 5120, 2, 3, 4, 4))
        with self.assertRaisesRegex(ValueError, "reversed"):
            metrics(calls[::-1])
