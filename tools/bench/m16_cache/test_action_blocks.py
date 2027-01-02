import struct
import unittest

from action_blocks import BLOCKS, GROUPS, block_returns, layout, payload, programs
from compare import LOAD, RECORD


class BlockTrial(unittest.TestCase):
    def test_capacity_dependent_split_preserves_every_block(self):
        ovl = bytearray(1295*2048)
        romd = bytearray((max(BLOCKS)+4)*2048)
        for g in GROUPS:
            struct.pack_into(">H", ovl, 14+g*8, 10000)
        for sector in BLOCKS:
            struct.pack_into(">I", romd, sector*2048, sector)
        for size, lengths in [(53248, (26, 17)), (42992, (18, 25))]:
            plan = layout(size)
            self.assertEqual(plan[14]+plan[209], BLOCKS)
            for (g, blocks), length in zip(plan.items(), lengths):
                blob = payload(ovl, romd, g, blocks)
                self.assertEqual(len(blob), length*2048)
                begin = GROUPS[g][1]*2048
                for index, sector in enumerate(blocks):
                    pos = begin+8192*index
                    self.assertEqual(blob[pos:pos+8192], romd[sector*2048:sector*2048+8192])
        ovl[252*2048-1] = 1
        with self.assertRaisesRegex(ValueError, "padding"):
            payload(ovl, romd, 14, BLOCKS[:3])

    def test_distinguish_normal_and_expanded_reads_of_same_group(self):
        raw = (b"40 S read OVL.BIN 246 6 12288 same abc\n"
               b"60 S read OVL.BIN 246 26 53248 same def\n")
        expanded = {(60, 14): (26, 0xdef)}
        self.assertEqual(programs(raw, {246: (14, 6)}, expanded),
                         [(40, 14, "disc"), (60, 14, "disc")])
        for bad in (raw.splitlines()[0], raw.replace(b"def", b"abc"), raw*2):
            with self.assertRaises(ValueError):
                programs(bad, {246: (14, 6)}, expanded)

    def test_need_a_real_miss_and_verified_answer(self):
        ranks = struct.pack(">10I", 1, 39, 846, LOAD, 310, 1024, 1024, 0, 0, 0)
        read = {"ranks.bin": ranks.ljust(2*RECORD, b"\0"),
                "answers.tsv": b"39 43 310 1024 1024 same\n"}.__getitem__
        block = bytes(8)+struct.pack(">H", 0x7000 | 311)
        def serve(copies):
            return block_returns(read, copies, block)
        good = [(40, 41, 846, 0)]
        self.assertEqual(serve(good), [310])
        for bad in (good*2, [(40, 44, 846, 0)], [(40, 41, 847, 0)]):
            with self.assertRaises(ValueError):
                serve(bad)
