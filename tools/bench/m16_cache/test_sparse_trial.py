import struct
import unittest

from sparse_trial import (FILL, LONG, PIECE, cadence, consumers, counters, eligible,
                          front_stats, music_start, returns, underruns)


class ReaderTrialTest(unittest.TestCase):
    def test_borrowed_refill_addresses(self):
        for p in (0x27f8000, 0x27f8bc0):
            raw = f"100 161 {p}\n".encode()
            self.assertEqual(front_stats(raw, dict(hit=1), 4000, borrow=True)["fills"], 1)
            with self.assertRaises(ValueError):
                front_stats(raw, dict(hit=1), 4000)
        for p in (0x273f090, 0x27f7fc0, 0x27f8001, 0x27f8c00):
            with self.assertRaises(ValueError):
                front_stats(f"100 161 {p}\n".encode(), dict(hit=1), 4000, borrow=True)

    def test_music_counter(self):
        data = b"field s6\n10 1\n11 1\n12 2\n13 3\n"
        self.assertEqual(underruns(data, 10, 12), 1)
        for bad in (data.replace(b"11 1", b"11 0"), data.replace(b"11 1", b"10 1"),
                    data.replace(b"12 2\n", b"")):
            with self.assertRaises(ValueError):
                underruns(bad, 10, 12)

    def test_closed_intervals(self):
        changes = [2, 4, 7, 11, 17, 27, 57]
        self.assertEqual(list(cadence(changes, 2).values()), [1]*6)
        self.assertEqual(list(cadence(changes, 5).values()), [0, 0, 1, 1, 1, 1])
        with self.assertRaises(ValueError):
            cadence([3, 3], 1)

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

    def test_music_lead(self):
        raw = (b"100 S read MUS2D.BIN 0 1 2048 same a\n"
               b"130 S nwread MUS2D.BIN 1 10 20480 same b\n"
               b"142 S read SND00.BIN 100 1 2048 same c\n"
               b"150 S nwread MUS2D.BIN 11 2 4096 same d\n")
        self.assertEqual(music_start(raw, 80, 152),
                         dict(header=20, first=50, second=70, between={"SND": 1}, gap=20, until_start=2))
        with self.assertRaises(ValueError):
            music_start(raw, 80, 149)
        for bad in (raw.replace(b"same", b"bad"), raw.replace(b"11 2", b"11 3"),
                    raw.replace(b"MUS2D", b"MUS2E"), raw.replace(b"142", b"129")):
            with self.assertRaises(ValueError):
                music_start(bad, 80, 152)

    def test_split_accounting(self):
        raw = (b"1000 161 init 256\n1001 161 hit 0 62 4 64 256\n"
               b"1002 161 hit 0 80 4 64 256\n1003 162 miss 0 190 4 64 256\n")
        log = f"1001 161 {0x273f092}\n1003 162 0\n".encode()
        stats = returns(raw, 4000, helpers=True, split=log)
        self.assertEqual(stats["split"], {"hit": 1, "miss": 1})
        full = f"1002 161 {0x273f090}\n".encode()
        self.assertEqual(front_stats(full, stats, 4000)["direct"], 0)
        for bad in (b"", log+log, log.replace(b"1001", b"1002"),
                    log.replace(b"162 0", b"162 1"), log.replace(b"161", b"162")):
            with self.assertRaises(ValueError):
                returns(raw, 4000, helpers=True, split=bad)
        with self.assertRaises(ValueError):
            returns(raw.replace(b"62 4", b"63 4"), 4000, helpers=True, split=log)
