import struct
import unittest
from title_pack import pack, title_keys


class TitlePack(unittest.TestCase):
    def setUp(self):
        self.program = bytes(range(251))*16711
        self.program = self.program[:4194304]
        self.raw = self.program[:4096] + bytes(2048) + self.program[4096:8192]
        self.allow = bytearray(524288)

    def build(self, sectors=(3, 1, 3, 0), **limits):
        budgets = dict(tables=2, arena=4288, sector_limit=3)
        budgets.update(limits)
        return pack(sectors, self.raw, self.program, self.allow,
                    {0: self.program[:2048]}, **budgets)

    def test_layout(self):
        self.allow[32*8] = 1
        blob = self.build()
        self.assertEqual(struct.unpack_from(">HHI63H", blob),
                         (63, 0, 192, *range(33, 96)))
        self.assertEqual(blob[134:192], bytes(58))
        self.assertEqual(blob[192:], self.program[33*64:96*64])

    def test_unverified_title(self):
        for size in (17920, 18432, 18433):
            with self.assertRaisesRegex(ValueError, "unverified title"):
                title_keys(bytes(size), self.program, self.allow)

    def test_budget(self):
        self.assertEqual(len(self.build()), 4288)
        for kw in (dict(tables=1), dict(arena=4287), dict(sector_limit=2)):
            with self.assertRaises(ValueError):
                self.build(**kw)

    def test_bridge(self):
        self.allow[32*8] = 1
        data = self.build(bridges=[32])
        self.assertEqual(data[192:], self.program[32*64:96*64])
        for bad in ([32, 32], [33], [31], [-1], [65536]):
            with self.assertRaisesRegex(ValueError, "bridge"):
                self.build(bridges=bad)
        self.allow[33*8] = 1
        with self.assertRaisesRegex(ValueError, "bridge"):
            self.build(bridges=[32])

    def test_source(self):
        for sectors in ((0,), (0, 2), (0, -1), (0, 3072), (3,), (0, 6)):
            with self.assertRaises(ValueError):
                self.build(sectors)
        self.raw = self.raw[:6144] + bytes(2048)
        with self.assertRaises(ValueError):
            self.build()
        with self.assertRaisesRegex(ValueError, "stale"):
            pack([0, 1], self.raw, self.program, self.allow, {0: bytes(2048)},
                 tables=2, arena=4288, sector_limit=3)

    def test_index_cap(self):
        raw = bytes(6144*8)
        with self.assertRaisesRegex(ValueError, "index budget"):
            pack([s for s in range(20) if s%3 != 2], raw, bytes(4194304),
                 self.allow, {}, tables=8, arena=65536, sector_limit=32)
