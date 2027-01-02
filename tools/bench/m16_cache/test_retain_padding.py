import random
import struct
import unittest

from action_preload import block_sum
from retain_padding import HEADER, SOURCE, TAIL, build, coverage, select, verify
from retain_pairs import Fill


def seal(block):
    struct.pack_into(">I", block, 0, block_sum(block[4:]))
    return bytes(block)


class PaddingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        block = bytearray(8192)
        struct.pack_into(">4H", block, 4, 1, 0, 0x2442, 3)
        block[12:TAIL] = bytes(range(256))*3
        cls.block = seal(block)
        source = random.Random(19).randbytes(8192) + bytes(range(256))*4
        cls.romd = source + bytes(SOURCE*2048-len(source)) + cls.block

    def test_mixed_raw_and_compressed(self):
        block = build(self.romd, (1, 8))
        self.assertEqual(block[4:TAIL], self.block[4:TAIL])
        self.assertLess(verify(self.romd, block, (1, 8)), 2048)
        self.assertEqual(len(block), 8192)

    def test_corruption_with_valid_block_sum(self):
        expected = (0, 8)
        for at in (12, TAIL, TAIL+8, TAIL+12, 8191):
            block = bytearray(build(self.romd, expected))
            block[at] ^= 1
            with self.assertRaises(ValueError):
                verify(self.romd, seal(block), expected)

    def test_occupied_or_oversized(self):
        block = bytearray(self.block)
        block[TAIL] = 1
        with self.assertRaises(ValueError):
            build(self.romd[:-8192]+seal(block), (1,))
        with self.assertRaises(ValueError):
            build(self.romd, tuple(range(8)))

    def test_fixed_plan_counts_each_entry_once(self):
        a = Fill(0, 1, window=(0, 0, 1024))
        b = Fill(0, 2, window=(0, 1024, 1024))
        c = Fill(4, 3, window=(4, 0, 1024), other_window=True)
        plan = (0, 8)
        result = coverage(self.romd, plan, [a, b, c, a])
        size = verify(self.romd, build(self.romd, plan), plan)
        self.assertEqual(result, dict(eligible=4, matched=3, distinct=2,
                                      exposed=1, keys=[0, 8], entry_bytes=size-HEADER))
        self.assertEqual(coverage(self.romd, plan, [b])["entry_bytes"], 0)

    def test_reject_exposed_or_rare_windows(self):
        a = Fill(0, 1, window=(0, 0, 1024))
        b = Fill(1, 2, window=(1, 0, 1024))
        c = Fill(2, 3, window=(2, 1024, 1024))
        self.assertEqual(select(self.romd, [[a, b], [a, b], [c]]), (0, 2))
        b.other_window = True
        self.assertEqual(select(self.romd, [[a, b], [a, b], [c]]), (0,))


if __name__ == "__main__":
    unittest.main()
