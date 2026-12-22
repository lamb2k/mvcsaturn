import struct
import unittest
from request_sectors import chain, resolve, sector_footprint, verify_overlay


class OverlayTest(unittest.TestCase):
    def setUp(self):
        self.disc = bytearray(6144)
        struct.pack_into(">4sIII", self.disc, 0, b"OVLE", 1, 2, 24)
        struct.pack_into(">IH", self.disc, 4096 + 4, 0x120, 4)
        struct.pack_into(">HHI", self.disc, 4096 + 16, 8, 1, 12)
        self.raw = self.disc[4096:]
        self.done = self.raw.copy()
        struct.pack_into(">I", self.done, 4, 0x220)

    def check(self, pointer=0x20c):
        return verify_overlay(self.disc, 0, 2048, 0x200, 0x100,
                              self.raw, self.done, pointer)

    def test_relocated(self):
        self.assertEqual(self.check(), 1)
        with self.assertRaisesRegex(ValueError, "range-list"):
            self.check(0x10c)
        self.done[6] ^= 1
        with self.assertRaisesRegex(ValueError, "relocated"):
            self.check()
        self.raw[-1] = 1
        with self.assertRaisesRegex(ValueError, "raw overlay"):
            self.check()

    def test_bad_positions(self):
        self.raw[9] = 6
        self.disc[4096:] = self.raw
        with self.assertRaisesRegex(ValueError, "position"):
            self.check()
        self.raw[19] = 2
        self.raw[11] = 6
        self.disc[4096:] = self.raw
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check()



class SectorTest(unittest.TestCase):
    def test_file_and_offset_identity_after_filtering(self):
        rows = [dict(field=i, req=1, rom=g, cap=n, dst=8) for i, (g,n) in enumerate(
            [(0x2001, 1024), (0x2001, 0x04000400), (0x4001, 2048)])]
        spans = chain(rows, b"", {"ROMD.BIN": 4096, "ROMG.BIN": 4096}, 0, 3)
        result = sector_footprint(spans)
        self.assertEqual(result["ROMD.BIN"], dict(runs=2, fields=2, payload=2048,
                                                   references=2, unique=1, repeated=1))
        self.assertEqual(result["ROMG.BIN"]["repeated"], 0)
        self.assertEqual(sector_footprint(spans[1:])["ROMD.BIN"]["repeated"], 0)
        for invalid in (list(reversed(spans)), [dict(spans[0], size=2049)],
                        [dict(spans[0], fields=0)], [dict(spans[0], sector=True)]):
            with self.assertRaises(ValueError):
                sector_footprint(invalid)

    def setUp(self):
        self.header = bytearray(4096)
        struct.pack_into(">4sIII", self.header, 0, b"OVLE", 1, 7, 2800)

    def test_layout(self):
        self.assertEqual(resolve(0, 4096, self.header), ("OVL.BIN", 7, 0, 2800, 2))
        self.assertEqual(resolve(0x8003, 4160, b""), ("ROMD.BIN", 9, 0, 4160, 3))
        self.assertEqual(resolve(0x4005, 2050, b""), ("ROMG.BIN", 5, 0, 2050, 2))
        self.assertEqual(resolve(0x2001, 4096, b""), ("ROMD.BIN", 1, 0, 4096, 2))
        for g,n in [(0, 25), (1, 4096), (0x2001, 3072), (0x8500, 4160)]:
            with self.assertRaises(ValueError):
                resolve(g, n, self.header)

    def test_adjacent_halves_and_clipped_history(self):
        rows = [dict(field=i, req=int(i != 1), rom=0x2001, cap=(off<<16)+1024, dst=i//4)
                for i,off in enumerate([0,0,0,0,1024,1024])]
        args = (self.header, {"ROMD.BIN": 4096}, 3, 6)
        a,b = chain(rows, *args)
        self.assertEqual((a["prior"], a["repeated"], a["fields"]), (1,0,1))
        self.assertEqual((b["offset"], b["repeated"], b["fields"]), (1024,1,2))
        with self.assertRaises(ValueError):
            chain(rows[::2], *args)
        self.assertIsNone(b["previous_slice_field"])
        rows[-1]["cap"] = 1024
        again = chain(rows, *args)[-1]
        self.assertEqual(again["previous_slice_field"], 2)
        with self.assertRaises(ValueError):
            chain(rows, self.header, {"ROMD.BIN": 2048}, 3, 6)
