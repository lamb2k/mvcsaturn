import unittest

from match_carry import carry_window, classify, coverage, deliveries


class CarryTest(unittest.TestCase):
    def test_overlapping_sources_are_alternatives(self):
        result = coverage({1: 4, 2: 3}, {"a": {1: (9, 12)}, "b": {1: (10, 15)}})
        self.assertEqual((result["events"], result["keys"], result["unlisted"]), (7, 2, 1))
        self.assertEqual(result["sources"]["a"], dict(keys=1, events=4, encoded_bytes=3))
        self.assertEqual(result["sources"]["b"], dict(keys=1, events=4, encoded_bytes=5))

    def test_timing_uses_last_byte_and_separates_same_field(self):
        spans = {1: (20, 24), 2: (23, 25)}
        misses = [(6, 1), (6, 2), (8, 2), (10, 3)]
        chunks = [(4, 24), (8, 48)]
        result = classify(misses, spans, chunks)
        self.assertEqual(result["delivery"], dict(earlier=1, same=1, later=1, outside_pack=1))
        self.assertEqual((result["distinct"], result["bytes_by_key"]), (2, 6))
        with self.assertRaises(ValueError):
            classify(misses, spans, chunks[:1])

    def test_repeated_payload_and_whole_file(self):
        records = [f"{i} S read MX09.BIN {j} {n} {n*2048} same {j:x}".encode()
                   for i in (5, 10) for j in range(0, 166, 10) for n in [min(10, 166-j)]]
        def verify(rows):
            return deliveries(b"\n".join(rows))
        self.assertEqual(verify(records), (5, 10, 10))
        for bad in (records[:-1], records[:-1]+[records[-1]+b"1"], records[:3]+records[4:]):
            with self.assertRaises(ValueError):
                verify(bad)

    def test_free_owner_is_insufficient_with_reserved_programs(self):
        def row(field, pages=(), programs=(), busy=()):
            owners = bytearray(691)
            for p in pages:
                owners[p] = 2
            for p in busy:
                owners[p] = 1
            return field, set(programs), owners, 0

        first = row(5, range(83))
        last = row(10, [*range(48), *range(574, 609)])
        def check(middle):
            return carry_window([first, middle, row(8), last], 5, 9, 10)
        result = check(row(6, busy=range(620, 638)))
        self.assertEqual(result["candidate_copy_bytes"], 196608)
        self.assertEqual(result["temporary_overlap"], 0)
        for conflict in (row(6, programs=[638]), row(6, busy=[574]), row(6, busy=[674])):
            with self.assertRaisesRegex(ValueError, "Staging conflict"):
                check(conflict)
        with self.assertRaisesRegex(ValueError, "Late ownership conflict"):
            carry_window([first, row(8), row(9, programs=[3]), last], 5, 9, 10)
        with self.assertRaisesRegex(ValueError, "No observed handoff"):
            carry_window([first, row(8, busy=[10]), last], 5, 9, 10)
