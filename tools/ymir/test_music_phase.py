import unittest

from music_phase import LOOP, STEP, UNIT, verified_progress
from music_progress import ROW, progress


def history(count, drift=0, mixed=False):
    position = 123 * UNIT + STEP
    for i in range(count + 1):
        pairs = 737 + (i % 7 == 0)
        if i:
            position += pairs * STEP
        observed = position - (STEP if mixed and i % 3 == 1 else 0)
        phase = (observed - STEP) % UNIT + STEP
        cursor = observed // UNIT + i * drift // count
        if mixed and i % 3 == 2 and phase >= UNIT:
            cursor -= 1
        yield ROW.pack(i, pairs, cursor % LOOP, phase, phase % UNIT + STEP,
                       1486, 14, 0x68000, 0, LOOP, 1, 1, 0, 24576, 24576,
                       16000, 2, 46, 55)


class PhaseTests(unittest.TestCase):
    def test_legal_sampling_offsets(self):
        blob = b"".join(history(3000, mixed=True))
        self.assertEqual(verified_progress(blob, 0, 3001, 46)["longest_flat"], 3000)

    def test_one_loop_drift_despite_identical_endpoints(self):
        count = 77749
        good = b"".join(history(count))
        bad = b"".join(history(count, LOOP))
        self.assertEqual(good[-ROW.size:], bad[-ROW.size:])
        clean = verified_progress(good, 0, count + 1, 46)
        self.assertEqual(progress(bad, 0, count + 1, 46)["wraps"], clean["wraps"] + 1)
        with self.assertRaisesRegex(ValueError, "phase"):
            verified_progress(bad, 0, count + 1, 46)
