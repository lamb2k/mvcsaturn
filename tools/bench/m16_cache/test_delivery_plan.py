import struct
import unittest

from delivery_plan import READS, SECTOR, intervals, receive, segments, stage_sum, verify_rebuild
from dual_partner import POOL, START, STOP


class Delivery(unittest.TestCase):
    stage = struct.pack(">HHI", 484, 0, 1024)+bytes(16*SECTOR-8)
    cold = bytes([31])*35*SECTOR + bytes(SECTOR) + bytes([99])*7*SECTOR + bytes(3*SECTOR)

    def test_adjacent_reads_disjoint_destinations(self):
        (_, n, dst), (pool_sec, pn, pool), (arena_sec, an, arena) = READS
        self.assertEqual([READS[0][0]+n, pool_sec+pn, arena_sec+an], [pool_sec, arena_sec, 1088])
        self.assertEqual([pool, arena], [POOL, START])
        self.assertLessEqual(pool+(pn+1)*SECTOR, dst)
        self.assertLessEqual(dst+n*SECTOR, START)
        self.assertEqual(arena+(an+3)*SECTOR, STOP)
        expected = self.stage, self.cold
        chunks = segments(*expected)
        self.assertEqual(receive(chunks, expected), expected)
        for i, part in enumerate(chunks):
            for length in range(0, len(part), SECTOR):
                bad = list(chunks)
                bad[i] = part[:length]
                with self.assertRaises(ValueError):
                    receive(bad, expected)
            bad = list(chunks)
            bad[i] = bytes([part[0]^1])+part[1:]
            with self.assertRaises(ValueError):
                receive(bad, expected)

    def test_checksum_follows_all_three_chunks(self):
        old = stage_sum(self.stage, self.cold)
        for stage, cold in [(self.stage[:-1]+b"x", self.cold),
                            (self.stage, b"x"+self.cold[1:]),
                            (self.stage, self.cold[:-3*SECTOR-1]+b"x"+bytes(3*SECTOR))]:
            new = stage_sum(stage, cold)
            before = bytes(536)+struct.pack(">I", old)
            after = bytes(536)+struct.pack(">I", new)
            verify_rebuild(before, after, old, new)
            for damaged in (before, after[:-1], b"x"+after[1:]):
                with self.assertRaises(ValueError):
                    verify_rebuild(before, damaged, old, new)

    def test_cold_only(self):
        for off in (35*SECTOR, -3*SECTOR, -1):
            bad = bytearray(self.cold)
            bad[off] = 7
            with self.assertRaises(ValueError):
                segments(self.stage, bad)
        with self.assertRaises(ValueError):
            segments(bytes(len(self.stage)), self.cold)

    def test_stale_tags(self):
        lo = 620*16
        hi = 638*16
        arena = 0x3000+62*16
        tags = {1: (lo-2, lo), 2: (lo, lo+1), 3: (hi-2, hi), 4: (hi, hi+1),
                5: (arena-1, arena), 6: (arena, arena+1), 7: (arena+80, arena+81)}
        self.assertEqual(intervals(tags), [2, 3, 6])
        self.assertEqual(intervals(tags, 252160), [2, 3, 5, 6])
