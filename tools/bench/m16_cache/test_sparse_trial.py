import struct
import unittest

from sparse_trial import FILL, LONG, PIECE, consumers, counters, eligible, front_stats, returns


class ReaderTrialTest(unittest.TestCase):
    def test_direct_return(self):
        for reg in range(16):
            self.assertTrue(eligible(1, 0, 0x6000 + 256*reg))
            self.assertTrue(eligible(2, 0, 0x6001 + 256*reg))
        for size, irq, op in ((2, 1, 0x6101), (1, 0, 0x6101), (1, 0, 0x6010),
                              (4, 0, 0x6002), (4, 0, 0x6403)):
            self.assertFalse(eligible(size, irq, op))

    def test_counts(self):
        def row(step, pc):
            return struct.pack("<12I", 9000, step, pc, 128, 0, 64, 2, 40, 0x61010009, 0, 0, 0)
        raw = row(160, LONG)+row(161, LONG)+row(161, FILL)+row(162, PIECE)+row(4001, LONG)
        self.assertEqual(consumers(raw, 4000),
                         dict(long=1, fill=1, piece=1, long_direct=1, fill_direct=1))
        with self.assertRaises(ValueError):
            consumers(raw[:-1], 4000)

    def test_reader(self):
        raw = (b"1000 161 init 256\n1001 161 hit 0 32 2 64 256\n"
               b"1001 161 hit 0 33 1 80 256\n1002 162 miss 0 128 1 80 256\n")
        self.assertEqual(returns(raw, 4000), dict(first_step=160, hit_keys=1, hit=2, miss=1))
        for bad in (raw.replace(b"hit", b"miss"), raw.replace(b"hit 0", b"hit 1"),
                    raw.replace(b"1002", b"999"), raw.replace(b" 2 64", b" 4 64")):
            with self.assertRaises(ValueError):
                returns(bad, 4000)

    def test_live_meter(self):
        def row(i, state=257):
            return struct.pack("<18I", i, i, i, i, 0, 0, 5, i, 0, 0, state, i, *([0]*6))
        self.assertEqual(counters(row(1)+row(2), 1, 2),
                         dict(samples=1, worst=5, hitch_increments=1))
        for raw in (row(1), row(1)+row(2, 0), row(1)+row(1)):
            with self.assertRaises(ValueError):
                counters(raw, 1, 2)

    def test_full_lookup_attribution(self):
        raw = f"100 161 {0x273f090}\n105 162 0\n".encode()
        self.assertEqual(front_stats(raw, dict(hit=3, miss=1), 4000),
                         dict(fills=1, misses=1, direct=2))
        with self.assertRaises(ValueError):
            front_stats(raw, dict(hit=3), 4000)

    def test_four_byte_helper(self):
        raw = b"1000 161 init 256\n1001 161 hit 0 60 4 64 256\n"
        with self.assertRaises(ValueError):
            returns(raw, 4000)
        self.assertEqual(returns(raw, 4000, helpers=True)["hit"], 1)
        with self.assertRaises(ValueError):
            returns(raw.replace(b" 60 ", b" 62 "), 4000, helpers=True)
