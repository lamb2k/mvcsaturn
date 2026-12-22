from hashlib import sha256
import unittest

from field_archive import pack, verify


class FieldArchive(unittest.TestCase):
    def setUp(self):
        self.rows = [(42, 1, 11, 8, b"abc"), (43, 2, 12, 8, b"abc"),
                     (68, 2, 12, 8, b"xyz"), (69, 2, 13, 8, b"abc")]
        self.fields = [42, 43, 68, 69]
        self.expected = [(*r[:4], sha256(r[4]).hexdigest()) for r in self.rows]
        self.index, self.blobs = pack(self.fields, self.rows, size=3)

    def test_repeated_and_returning_bytes(self):
        self.assertEqual(verify(self.expected, self.index, self.blobs, size=3), 6)
        self.assertEqual([(*r[:4], self.blobs[r[4]]) for r in self.index], self.rows)

    def test_timing_and_payload_mutations(self):
        for i in range(5):
            changed = list(self.index)
            row = list(changed[1])
            row[i] = row[i]+1 if i < 4 else self.index[2][4]
            changed[1] = row
            with self.assertRaises(ValueError):
                verify(self.expected, changed, self.blobs, size=3)
        for blobs in ({}, dict(self.blobs, unused=b"abc"),
                      {**self.blobs, self.index[0][-1]: b"xyz"}):
            with self.assertRaises(ValueError):
                verify(self.expected, self.index, blobs, size=3)

    def test_schedule(self):
        for rows in (self.rows[1:], self.rows[::-1], self.rows + self.rows,
                     [(*self.rows[0][:4], b"ab"), *self.rows[1:]]):
            with self.assertRaises(ValueError):
                pack(self.fields, rows, size=3)
