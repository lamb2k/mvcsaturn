"""Synthetic checks for the M16 draw profiler."""
import struct
import unittest

import draw_profile as dp


def pictures(*events):
    return [(f, hand, done, 0, 0, 0, 0, start + 10, shown + 10)
            for f, (hand, done, start, shown) in enumerate(events, 1)]


def trace():
    scope = []
    data = bytearray()
    for f in range(1, 257):
        scope.append((f, 0, 0, 0, 0, 0, 1))
        data.extend(dp.COARSE.pack(f, 1, *([0] * (dp.GROUPS - 1))))
        if f % dp.BUCKET == 0:
            data.extend(dp.DETAIL.pack(dp.BUCKET, *([0] * (dp.DETAIL.size // 4 - 1))))
    return data, scope


class DrawProfile(unittest.TestCase):
    def test_delay(self):
        rows = pictures((0, 0, 0, 0), (1, 0, 0, 0), (1, 0, 1, 0),
                        (1, 1, 1, 0), (2, 1, 1, 1))
        self.assertEqual(dp.picture_times(rows, 1, 5), dict(
            complete_jobs=1, ambiguous_displays=0, handoff_to_start=1,
            start_to_display=2, start_to_completion=1))

    def test_double_display(self):
        rows = pictures((0, 0, 0, 0), (1, 1, 1, 0), (2, 2, 2, 2),
                        (3, 3, 3, 2), (3, 3, 3, 3))
        result = dp.picture_times(rows, 1, 5)
        self.assertEqual(result["complete_jobs"], 1)
        self.assertEqual(result["ambiguous_displays"], 2)
        self.assertEqual(result["start_to_display"], 1)

    def test_invalid_order(self):
        for event in [(2, 0, 0, 0), (1, 0, 0, 1), (2, 2, 2, 2), (1, 1, 0, 0)]:
            with self.subTest(event=event), self.assertRaises(ValueError):
                rows = pictures((0, 0, 0, 0), (1, 1, 1, 1),
                                tuple(v + 1 for v in event))
                dp.picture_times(rows, 1, 3)

    def test_recorder(self):
        raw = struct.pack("<32I", 1, 10, *([0] * 30))
        self.assertEqual(dp.text_rows(raw.replace(b"\n", b"\r\n"))[0][1], 10)
        for invalid in [raw, raw[:-1], bytes(128), b""]:
            with self.assertRaises(ValueError):
                dp.text_rows(invalid)

    def test_full_batches(self):
        data, scope = trace()
        groups, detail, batches = dp.draw_counts(data, scope, 1, 256)
        self.assertEqual((groups[0], detail[0], batches), (255, 128, 1))
        with self.assertRaises(ValueError):
            dp.draw_counts(data, scope, 1, 255)

    def test_corruption(self):
        data, scope = trace()
        for invalid in (data[:-1], data + b"x", data[:17]):
            with self.assertRaises(ValueError):
                dp.draw_counts(invalid, scope, 1, 256)
        for position in [0, 4, dp.COARSE.size * 128]:
            broken = data.copy()
            broken[position] ^= 1
            with self.assertRaises(ValueError):
                dp.draw_counts(broken, scope, 1, 256)


if __name__ == "__main__":
    unittest.main()
