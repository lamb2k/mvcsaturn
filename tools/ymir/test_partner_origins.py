import struct
import unittest

import partner_origins as po


def record(i=1, key=5, pc=po.DRAW, call=7000, ptr=po.SNAP, field=7000):
    return po.RECORD.pack(i, key, pc, call, ptr, field)


def bank(key):
    return struct.pack("<2048I", 80 << 16 | 16, key << 16, 0x8000, *([0] * 2045))


class Origins(unittest.TestCase):
    def setUp(self):
        self.hit = dict(key=5, field=7000, cpu=1, placements=[(350, -15, 0, 1)])
        self.absent = dict(self.hit, placements=[])

    def test_mixed_same_key_and_both_banks(self):
        raw = record()
        for i, pointer in enumerate(po.BANKS, 2):
            raw += record(i=i, pc=po.PREFETCH, ptr=pointer) + bank(5)
        events = [self.hit, self.absent, self.hit]
        x, y, z = po.check(raw, events)
        self.assertEqual([x["prefetch"], y["prefetch"], z["prefetch"]], [False, True, True])
        self.assertEqual(x["placements"], self.hit["placements"])
        self.assertEqual(y["placements"], [(0, 0, 0, 0)])
        self.assertEqual(z["placements"], y["placements"])
        self.assertTrue(all(r["in_crop"] for r in (x, y, z)))
        self.assertEqual(po.check(b"", []), [])

    def test_boundary_and_offscreen(self):
        for x, y in [(-16, 0), (0, -16), (352, 0), (0, 224)]:
            item = dict(self.hit, placements=[(x, y, 0, 1)])
            result, = po.check(record(call=6999), [item])
            self.assertFalse(result["in_crop"])

    def test_binding(self):
        for raw in [record(i=0), record(key=6), record(pc=0), record(call=6998),
                    record(call=7001), record(ptr=po.BANKS[0]), record(field=7001),
                    record(pc=po.PREFETCH), b"", record()[:-1], record() + b"x"]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                po.check(raw, [self.hit])
        for item in [dict(self.hit, cpu=0), self.absent]:
            with self.assertRaises(ValueError):
                po.check(record(), [item])

    def test_never_fall_back_to_snap_for_prefetch(self):
        header = record(pc=po.PREFETCH, ptr=po.BANKS[0])
        for data in [bank(6), bank(5)[:-1], bytes(8192), bank(5) + b"x"]:
            with self.assertRaises(ValueError):
                po.check(header + data, [self.hit])


if __name__ == "__main__":
    unittest.main()
