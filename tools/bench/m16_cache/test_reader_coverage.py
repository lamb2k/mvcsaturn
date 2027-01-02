import unittest

from reader_coverage import INLINE, consumed, inline_site, source


class ReaderCoverageTest(unittest.TestCase):
    def test_crossing_needs_one_store(self):
        direct = {0, 1}
        packed = {2, 3}
        def classify(k):
            return source(k*64+62, 4, direct, packed, set(range(5)), set(range(6)))
        self.assertEqual([classify(k) for k in range(6)],
                         ["mapped", "split_stores", "bank", "skipped", "other_list", "unlisted"])

    def test_only_known_even_four_byte_calls(self):
        self.assertTrue(inline_site(INLINE, 0, 4, 62))
        self.assertTrue(inline_site(INLINE, 0, 4, 0x3ffffc))
        for row in [(INLINE+2, 0, 4, 62), (INLINE, 1, 4, 62), (INLINE, 0, 2, 62),
                    (INLINE, 0, 4, 61), (INLINE, 0, 4, 0x3ffffe)]:
            self.assertFalse(inline_site(*row))

    def test_no_consumption_file_only_for_misses(self):
        opening = b"1 161 init 4000\n"
        log = opening + f"2 161 miss 0 90 4 {INLINE} 4000\n".encode()
        self.assertEqual(consumed(log, b"", allow_misses_only=True), {"miss": 1})
        with self.assertRaises(ValueError):
            consumed(log, b"")
        for raw in (opening, log.replace(b"miss", b"hit")):
            with self.assertRaises(ValueError):
                consumed(raw, b"", allow_misses_only=True)

    def test_join_at_consumer(self):
        log = (f"1 161 init 4000\n2 161 hit 0 62 4 {INLINE} 4000\n"
               f"2 161 miss 0 90 4 {INLINE} 4000\n3 162 hit 0 100 2 30 4000\n").encode()
        good = b"2 161 62 4000\n"
        self.assertEqual(consumed(log, good), {"hit": 1, "miss": 1, "crossing_hits": 1})
        for raw in (b"", good*2, b"1 161 62 4000", b"2 162 62 4000", b"2 161 62 4096"):
            with self.assertRaises(ValueError):
                consumed(log, raw)
        with self.assertRaises(ValueError):
            consumed(log.replace(b"hit 0", b"hit 1"), good)
