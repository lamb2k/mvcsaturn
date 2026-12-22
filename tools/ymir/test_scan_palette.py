import unittest

from scan_palette import audit, isolate_changes, LINES, SAMPLE


class TestPictureChanges(unittest.TestCase):
    def isolate(self, control="aabb", first="00bb", second="aa00", both="0000"):
        frames = (bytes(v for c in s.encode() for v in (0, 0, c, 255))
                  for s in ("0000", control, first, second, both))
        return isolate_changes(*frames, width=2)

    def test_disjoint_and_overlapping_rows(self):
        self.assertEqual(self.isolate(), [{0: 2}, {1: 2}])
        self.assertEqual(self.isolate(first="0a0b", second="a0b0"), [{0: 1, 1: 1}] * 2)

    def test_common_failures(self):
        for args in (dict(first="00b"), dict(both="000b"), dict(first="a0bb"),
                     dict(first="000b"), dict(second="ca00"), dict(control="0abb"),
                     dict(first="0000", second="aabb")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.isolate(**args)


class TestScanPalette(unittest.TestCase):
    timed = {11: {"bank": 1, "spriteHash": (4 << 32) | 3}}

    def trace(self, override=None):
        parts = []
        for line in LINES:
            values = [10, line, int(224 <= line < 262), 15, 0, 1,
                      int(line <= 224), 5, 4, 5, 4, 3, 4, bytes(4096)]
            if line == 101:
                values[-1] = bytes([1, 2, 0, 3]) + bytes(4092)
            if override and line == override[0]:
                values[override[1]] = override[2]
            parts.append(SAMPLE.pack(*values))
        return b"".join(parts)

    def test_mid_field_change_restored_before_last_line(self):
        sample, = audit(self.trace(), self.timed, 10, 1)
        self.assertTrue(sample["switched"])
        self.assertEqual(sample["intervals"], [[1, 101, 2], [101, 103, 2]])

    def test_visible_serial_changes_only(self):
        for line in (261, 262, 224):
            sample, = audit(self.trace((line, 8, 5)), self.timed, 10, 1)
            self.assertEqual(sample["visible_serial_changes"], [])
        sample, = audit(self.trace((103, 8, 5)), self.timed, 10, 1)
        self.assertEqual(sample["visible_serial_changes"],
                         [[101, 103, 4, 5, 4, 4], [103, 223, 5, 4, 4, 4]])
        sample, = audit(self.trace((223, 10, 5)), self.timed, 10, 1)
        self.assertEqual(sample["visible_serial_changes"], [[103, 223, 4, 4, 4, 5]])

    def test_incomplete_or_misaligned_trace(self):
        for data in (self.trace()[:-1], self.trace() * 2, self.trace((0, 1, 1)),
                     self.trace((262, 2, 1)), self.trace((1, 0, 11))):
            with self.assertRaises(ValueError):
                audit(data, self.timed, 10, 1)
        with self.assertRaises(ValueError):
            audit(self.trace(), {10: self.timed[11]}, 10, 1)

    def test_mid_display_swap_or_hash_drift(self):
        for change in ((1, 6, 0), (223, 12, 0), (0, 11, 2), (261, 3, 16)):
            with self.assertRaises(ValueError):
                audit(self.trace(change), self.timed, 10, 1)
