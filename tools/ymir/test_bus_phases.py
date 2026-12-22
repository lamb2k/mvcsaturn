import struct
import unittest
from bus_phases import phase_windows


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.samples = b"".join(struct.pack(">III4s", f, 4, 16, bytes(4))
                                for f in range(9, 13))
        self.bus = (struct.pack(">5I", 10, 0, 1, 8, 4)
                    + struct.pack(">9I", 11, 2, 0, 1, 1, 9, 1, 1, 0)
                    + struct.pack(">3I", 12, 0, 0))
        self.reads = b"".join(struct.pack(">I", f) + mask.to_bytes(128, "little")
                              for f, mask in [(10, 0), (11, 0), (12, 1 << 10)])

    def split(self, cuts, **kw):
        return phase_windows(self.samples, self.bus, self.reads,
                             range(8, 12), 16, 9, 13, cuts, **kw)

    def test_cut_claim_and_release(self):
        whole, parts = self.split([11, 12])
        self.assertEqual(whole["runs"], [(11, 12)])
        self.assertEqual(parts[10, 11]["written_unowned"], [8])
        self.assertEqual(parts[11, 12]["owners"]["transient_pages"], [9])
        self.assertEqual(parts[12, 13]["read_unowned"], [10])
        self.assertEqual([v["longest"] for v in parts.values()], [3, 2, 2])
        self.assertEqual(self.split([], exclude=[11])[0]["longest"], 0)

    def test_different_free_ranges_cannot_be_combined(self):
        whole, parts = self.split([11], exclude=[11])
        self.assertTrue(all(v["longest"] for v in parts.values()))
        self.assertEqual(whole["longest"], 0)

    def test_reject_bad_edges_and_missing_records(self):
        for cuts in ([10], [13], [11, 11], [12, 11], [11.0]):
            with self.assertRaises(ValueError):
                self.split(cuts)
        for key in ("samples", "reads", "bus"):
            saved = getattr(self, key)
            setattr(self, key, saved[:-1])
            with self.assertRaises(ValueError):
                self.split([11])
            setattr(self, key, saved)
        self.reads = None
        with self.assertRaises(ValueError):
            self.split([])
