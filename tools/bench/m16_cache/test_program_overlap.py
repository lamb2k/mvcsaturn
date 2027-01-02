import struct
from unittest import TestCase

from program_overlap import SAVE, RECORD, SUM_PC, PUT, LOAD, intervals, saves, overlaps, failures


class ProgramOverlapTest(TestCase):
    def test_partial_and_scattered(self):
        self.assertEqual(list(intervals(4100, (0x41, 0x21, 0), 5)),
                         [(16384, 20480), (8192, 8196)])
        for runs in [(0x41, 0x41), (0x41,), (0x42,), (0x40, 0x21)]:
            with self.assertRaises(ValueError):
                list(intervals(4100, runs, 5))

    def test_require_successful_save(self):
        raw = bytearray(SAVE*2)
        struct.pack_into(">4I", raw, 0, 100, 3, 18, 7)
        struct.pack_into(">4I", raw, SAVE, 102, 4, 18, 7)
        self.assertEqual(list(saves(raw, 10)), [])
        struct.pack_into(">HH8xH", raw, SAVE+1328, 19, 256, 0x11)
        self.assertEqual(list(saves(raw, 10)), [(100, 102, 18, [(4096, 4352)])])

    def test_boundaries(self):
        spans = [(9, 11, 3, [(256, 512)])]
        self.assertEqual(overlaps(spans, 8, 12, 511, 600), [3])
        for args in [(8, 12, 512, 600), (8, 12, 0, 256), (9, 12, 256, 512), (8, 11, 256, 512)]:
            self.assertEqual(overlaps(spans, *args), [])

    def test_later_sector_in_multi_sector_call(self):
        raw = bytearray(RECORD*4)
        struct.pack_into(">5I", raw, 0, 1, 4, 2, PUT, 21)
        struct.pack_into(">5I", raw, RECORD, 1, 5, 2, 0, 21)
        struct.pack_into(">I", raw, RECORD+1324, 1)
        struct.pack_into(">HHI", raw, RECORD+40, 21, 17, 313)
        struct.pack_into(">7I", raw, RECORD*2, 2, 12, 10, LOAD, 19, 0, 2049)
        struct.pack_into(">HHIHHI", raw, RECORD*2+40, 21, 17, 313, 20, 18, 19)
        struct.pack_into(">5I", raw, RECORD*3, 2, 12, 10, 0, 19)
        struct.pack_into(">I", raw, RECORD*3+1332, 1)
        spans = [(6, 7, 5, [(4352, 4552)])]
        branches = f"2 {SUM_PC} 19\n2 {SUM_PC} 314".encode()
        row, = failures(raw, branches, spans, 8, 13)
        self.assertEqual(row, dict(update=9, sector=20, stored=5, failed=12, groups=[5]))
        with self.assertRaises(ValueError):
            list(failures(raw, branches.replace(b"314", b"313"), spans, 8, 13))
