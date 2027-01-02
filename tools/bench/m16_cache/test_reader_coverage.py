import struct
import unittest

from reader_coverage import INLINE, LONG, caller_sites, consumed, inactive_inline, inline_site, source


class ReaderCoverageTest(unittest.TestCase):
    def test_retention_ends_before_next_update(self):
        def row(step):
            return struct.pack("<12I", step, step, LONG, 0, 0, 0x32933e, 4, 0x0602e8f4, 0, 0, 0, 0)
        old = row(1)+row(4001)
        new = row(1)*6117+row(4000)
        dispatch = b"1 161 init 4000\n4000 4000 hit 0 2791532 4 100856596 101352348\n"
        def check(data=new, log=dispatch, retained=True):
            return inactive_inline((old, 4001), (data, 4000), log, b"", retained=retained)
        self.assertEqual(check()["trial_records"], 6118)
        for bad in (new[48:], new[:-48], new[:-48]+row(3999)):
            with self.assertRaises(ValueError):
                check(bad)
        with self.assertRaises(ValueError):
            check(log=dispatch.replace(b"2791532", b"2791528"))
        with self.assertRaises(ValueError):
            check(retained=False)

    def test_unused_site_requires_both_caller_streams_and_no_dispatch(self):
        def row(step, ret):
            return struct.pack("<12I", step, step, LONG, 0, 0, 62, 4, ret, *([0]*4))
        good = row(1, 100)+row(4001, 104)
        dispatch = b"1 161 init 4000\n2 161 hit 0 62 4 100 4000\n"
        def check(a=good, b=good, d=dispatch, log=b""):
            return inactive_inline((a, 4001), (b, 4001), d, log)
        self.assertEqual(check(), dict(exercised=False, control_records=2, trial_records=2))
        for bad in (b"", good[48:], good[:-48], good[:-1], row(1, INLINE)+good[48:]):
            with self.assertRaises(ValueError):
                check(a=bad)
            with self.assertRaises(ValueError):
                check(b=bad)
        with self.assertRaises(ValueError):
            check(d=dispatch.replace(b" 100 ", f" {INLINE} ".encode()))
        with self.assertRaises(ValueError):
            check(log=b"2 161 62 4000\n")

    def test_trace_sites(self):
        def sample(irq, step):
            return struct.pack("<12I", 10, step, LONG, 0, irq, 126, 4, 900, 0x6403d038, 0, 0, 0)
        target = {(10, 8, 126, 4, 900): "mapped"}
        self.assertEqual(caller_sites(sample(1, 8)+sample(0, 9), target),
                         [dict(field=10, update=7, address=126, size=4, caller=hex(900),
                               interrupt=True, instruction="0x6403", source="mapped")])
        with self.assertRaises(ValueError):
            caller_sites(sample(0, 8)+sample(1, 8), target)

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
