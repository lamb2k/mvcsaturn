import struct
import unittest

import partner_misses as pm


class MissReplay(unittest.TestCase):
    def setUp(self):
        self.row = [6999, 1, 1, 0x10005, 111, 109, 0x08080000, 0x003c0044,
                    0xffffffff, 18, 0, 0] + [0] * 130
        self.row[14:17] = [0x32, 0x1010, 2]
        self.row[32:34] = [2, 19]
        self.row[37:39] = [0x10000, 0x10006]
        self.snaps = struct.pack("<2048I", 0x2000, 5 << 16, 0x8000, *([0] * 2045))
        self.distinct = struct.pack("<I", 0x08010005)
        self.count = 1

    def check(self, extra=b""):
        boundary = [0] * 44
        boundary[2], boundary[12], boundary[28] = 7000, 111, self.count
        return pm.check(pm.MISS.pack(*self.row) + extra, self.snaps, self.distinct,
                        pm.SERVICE.pack(*boundary), stage=8, picks=(60, 68), end=7001)

    def test_key_bank_and_helper(self):
        event, = self.check()
        self.assertEqual(event["ready"], [19])
        self.assertEqual(event["candidates"], [19])
        self.assertEqual(event["actors"][0], (0x321010, 2))
        self.assertEqual(len(event["placements"]), 1)
        self.snaps = self.snaps.replace(b"\x00\x20", b"\x00\x00", 1)
        self.assertFalse(self.check()[0]["placements"])

    def test_repeats_only_enter_settled_list_once(self):
        second = self.row.copy()
        second[1], second[10], second[11] = 2, 1, 1
        self.snaps *= 2
        self.count = 2
        self.assertEqual(len(self.check(pm.MISS.pack(*second))), 2)

    def test_waiting_is_distinct_from_busy(self):
        self.row[32] = 1
        self.row[36] = 1
        self.assertFalse(self.check()[0]["busy"])
        self.row[36] = 0
        self.distinct = b""
        self.assertTrue(self.check()[0]["busy"])
        self.row[32] = 5
        self.assertTrue(self.check()[0]["busy"])

    def test_reject_drift(self):
        for index, bad in [(0, 7000), (1, 0), (3, 6), (4, 112), (6, 0x08090000), (7, 0x0044003c),
                           (8, 10), (10, 1), (11, 1), (32, 6), (33, 58)]:
            with self.subTest(index=index):
                old, self.row[index] = self.row[index], bad
                with self.assertRaises(ValueError):
                    self.check()
                self.row[index] = old
        self.snaps = b""
        with self.assertRaises(ValueError):
            self.check()

    def test_zero_hit_control(self):
        boundary = [0] * 44
        boundary[2] = 7000
        self.assertEqual(pm.check(b"", b"", b"", pm.SERVICE.pack(*boundary),
                                  stage=8, picks=(60, 68), end=7001), [])
