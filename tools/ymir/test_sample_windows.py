import struct
import unittest

from music_overlap import sample_windows


class SampleWindows(unittest.TestCase):
    def audit(self, clock=(10, 12, 14, 16), first=10, wrong=(), width=1,
              pins=None, truncate=False):
        rows = [dict(field=20+i, pcm_frames=c) for i,c in enumerate(clock)]
        if pins is None:
            pins = list(enumerate(clock, 20))
        data = b"".join(struct.pack("<HH", (i-first)*5944//16384 % 61440,
                                    256 if i in wrong else 0)
                        for i in range(first, clock[-1]))
        return sample_windows(data[:-4] if truncate else data, bytes(len(data)),
                              rows, pins, first=first, stop=clock[-1], width=width)

    def test_exact_boundary_and_last_callback(self):
        r = self.audit(wrong=(14, 15))
        self.assertEqual((r["start"], r["end"], r["mismatches"]), (22, 23, 2))
        self.assertEqual((r["affected_fields"], r["previous_lap"]), (1, 0))

    def test_late_start_counts_partial_only_in_total(self):
        r = self.audit(first=11, wrong=(11, 12, 14))
        self.assertEqual((r["lead_in"], r["first_full"], r["start"]), (1, 21, 21))
        self.assertEqual((r["active_mismatches"], r["mismatches"]), (3, 1))

    def test_preroll_and_variable_clock(self):
        r = self.audit(clock=(10, 11, 14, 16), first=7, wrong=(7, 11, 15), width=2)
        self.assertEqual((r["full"]["mismatches"], r["active_mismatches"]), (3, 2))
        self.assertEqual((r["start"], r["callbacks"], r["mismatches"]), (21, 5, 2))

    def test_invalid_windows(self):
        for kw in (dict(width=0), dict(width=4), dict(first=13, width=2),
                   dict(pins=[(20,10),(21,13),(22,14),(23,16)]),
                   dict(clock=(10,12,12,16)), dict(truncate=True)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.audit(**kw)

    def test_independent_previous_lap_peak(self):
        # The first field after wrap contains three unrelated errors.
        # Only the second field replays the previous lap.
        wrap = (61440*16384+5943)//5944
        payload = bytes(61440) + bytes([1])*8
        data = bytearray()
        for i in range(wrap+6):
            pos = i*5944//16384
            value = payload[pos]
            if wrap <= i < wrap+3:
                value = 2
            elif wrap+3 <= i < wrap+5:
                value = 0
            data.extend(struct.pack("<HH", pos % 61440, value << 8))
        pins = [(40, wrap), (41, wrap+3), (42, wrap+6)]
        rows = [dict(field=f, pcm_frames=c) for f,c in pins]
        r = sample_windows(data, payload, rows, pins, first=0, stop=wrap+6, width=1)
        self.assertEqual((r["start"], r["mismatches"], r["previous_lap"]), (40, 3, 0))
        self.assertEqual(r["previous_lap_peak"], dict(start=41, end=42, callbacks=3,
                                                    mismatches=2, previous_lap=2))
        self.assertEqual((r["active_mismatches"], r["active_previous_lap"]), (5, 2))

    def test_no_previous_lap_matches_selects_first_full_field(self):
        r = self.audit(first=11, wrong=(14, 15))
        self.assertEqual(r["start"], 22)
        self.assertEqual(r["previous_lap_peak"]["start"], 21)
        self.assertEqual(r["previous_lap_peak"]["previous_lap"], 0)
