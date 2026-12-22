import struct
import unittest

from super_opening import _merge_quads, extend_st02


class OpeningTest(unittest.TestCase):
    # Existing order is blank, B, A. Rebuilding the pool visits A before B.
    original = bytes(128) + b"B" * 128 + b"A" * 128
    cells = bytes(128) + b"A" * 128 + b"B" * 128 + b"C" * 128
    native = {4: (0, 2, 0x4001, 0xc002)}
    source = {4: ((0, 0), (1, 0), (2, 1), (1, 3)),
              2: ((3, 0), (1, 2), (2, 3), (0, 0))}

    def test_preserve_indices_and_flips(self):
        records = _merge_quads(self.native, self.source, self.cells, self.original)
        self.assertEqual(struct.unpack(">10H", records),
                         (2, 3, 0x8002, 0xc001, 0, 4, *self.native[4]))

    def test_negative_control_changes_only_added_quadrants(self):
        records = _merge_quads(self.native, self.source, self.cells, self.original, masked=True)
        self.assertEqual(struct.unpack(">10H", records), (2, 65535, 65535, 65535, 65535, 4, *self.native[4]))

    def test_invalid_native(self):
        for original in (bytes(384), self.original[128:] + bytes(128), self.original[:-1]):
            with self.assertRaises(ValueError):
                _merge_quads(self.native, self.source, self.cells, original)
        with self.assertRaisesRegex(ValueError, "changed native"):
            _merge_quads({4: (0, 2, 1, 2)}, self.source, self.cells, self.original)

    def test_bad_masked_inputs_still_fail(self):
        for row in ([(0, 0)] * 3, [(4, 0)] * 4, [(0, 4)] * 4):
            with self.assertRaisesRegex(ValueError, "quadrant"):
                _merge_quads(self.native, {**self.source, 2: row}, self.cells, self.original, masked=True)

    def test_other_stage_rejected_before_reading_art(self):
        with self.assertRaisesRegex(ValueError, "ST02"):
            extend_st02(b"unrelated", None)


if __name__ == "__main__":
    unittest.main()
