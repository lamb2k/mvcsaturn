import unittest

from stream_lead import COMBINED, SECTOR, commits, deliveries, digest


class StreamLead(unittest.TestCase):
    def setUp(self):
        self.data = b"".join(bytes([i])*SECTOR for i in range(13))
        self.intervals = [(10, 12, "first_music", (100, 3)),
                          (15, 19, "first_music", (103, 10))]
        self.transfers = [(10, 12, 12), (15, 19, 19)]
        self.trace = (b"read 10 10 3\nheader 12 12 3\ncommit 12 12 4096\ncopy 12 12 4096\n"
                      b"lead 13 13 4096\ncommit 19 19 20480\ncopy 19 19 20480\nkey 20 20 24576\n")
        self.rows = b""
        for i, (offset, size) in enumerate(COMBINED):
            block = self.data[offset*SECTOR:(offset+size)*SECTOR]
            self.rows += ("%d S %s MUS2D.BIN %d %d %d same %x\n" %
                          (self.transfers[i][2], "nwread" if i else "read", offset, size,
                           len(block), digest(block))).encode()

    def check(self):
        return deliveries(self.rows, self.intervals, 100, self.data, 5, 20, COMBINED)

    def test_full_cover(self):
        self.assertEqual(self.check(), (self.transfers, 0))
        self.assertEqual(commits(self.trace, range(1, 4002), self.transfers, 20), (1, 1))

    def test_bad_ring_count(self):
        with self.assertRaisesRegex(ValueError, "ring operation"):
            commits(self.trace.replace(b"24576", b"20480"), range(1, 4002), self.transfers, 20)

    def test_check_time(self):
        with self.assertRaisesRegex(ValueError, "disagree"):
            commits(self.trace, range(1, 4002), self.transfers, 24)

    def test_no_double_charge(self):
        self.intervals.insert(0, (6, 9, "repeat_music", (100, 3)))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.check()

    def test_cut_not_full_read(self):
        self.intervals[0] = (10, 12, "cut_music", (100, 3))
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.check()

    def test_contents(self):
        self.data = self.data[:-1]+b"X"
        with self.assertRaisesRegex(ValueError, "bytes"):
            self.check()

    def test_header_size(self):
        self.rows = self.rows.replace(b"0 3 6144", b"0 1 2048")
        with self.assertRaisesRegex(ValueError, "transfer"):
            self.check()


if __name__ == "__main__":
    unittest.main()
