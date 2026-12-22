import unittest
import effect_blocks as eb


class Blocks(unittest.TestCase):
    def test_row_pool(self):
        import struct
        table = {**self.table, 14: [(1, 1), (4, 2), (5, 0), (3, 3)]}
        self.assets[2] = bytes(range(128))
        names, order, boundary, rows, ids, tail = eb.row_pool(self.assets, table, {0: 17}, 2)
        self.assertEqual((order, boundary), ([4, 5, 2, 1, 3], 3))
        self.assertEqual(len(rows), 16)
        restored = b"".join(rows[8*i:8*i+8] for i, in struct.iter_unpack(">H", ids)) + tail
        self.assertEqual(restored, b"".join(self.assets[k] for k in order))
        for code, group in table.items():
            for (key, flip), word in zip(group, names[code], strict=True):
                self.assertEqual(word >> 14, flip)
                self.assertEqual(word & 16383, order.index(key) if key else 8192+17)
        for bad in (0, -1, 4, True):
            with self.assertRaises(ValueError):
                eb.row_pool(self.assets, table, {0: 17}, bad)

    def setUp(self):
        self.assets = {k: bytes([k]) * 128 for k in range(1, 6)}
        self.table = {13: [(0, 2), (2, 1), (1, 3), (3, 0)]}
        self.args = self.assets, self.table, {0: 17}, [{1, 3, 5}, {2}]

    def test_roundtrip(self):
        data, order = eb.encode(*self.args, limit=2)
        names, chunks = eb.decode(data)
        self.assertEqual(order, [4, 1, 3, 5, 2])
        self.assertEqual(list(map(len, chunks)), [128, 256, 128, 128])
        self.assertEqual(b"".join(chunks), b"".join(self.assets[k] for k in order))
        self.assertEqual(names[13], [0xa011, 0x4004, 0xc001, 2])

    def test_invalid(self):
        data, _ = eb.encode(*self.args)
        for bad in [data[:9], data[:-1], data + b"x", data[:40] + bytes([data[40]^1]) + data[41:]]:
            with self.assertRaises(ValueError):
                eb.decode(bad)
        for key in [1, 0]:
            with self.assertRaises(ValueError):
                eb.encode(self.assets, self.table, {key: 8192}, [])
        with self.assertRaises(ValueError):
            eb.encode(*self.args, limit=65)

    def test_model_input(self):
        import struct
        import zlib
        data, _ = eb.encode(*self.args, limit=2)
        jobs = list(eb.model_jobs(data))
        self.assertEqual([raw for _, raw in jobs], eb.decode(data)[1])
        for job, raw in jobs:
            magic, src, fid, blob, size, dst, length, count = struct.unpack_from(">8I", job)
            self.assertEqual((magic, src, fid, size, count), (0x584C4A42, blob, 3, len(job)-32, 0))
            self.assertEqual(struct.unpack_from(">II", job, 32), (dst, len(raw)))
            self.assertEqual(zlib.decompress(job[80:-4], -15), raw)
            self.assertEqual(job[-4:], bytes(4))

    def test_raw_image(self):
        data, order = eb.encode(*self.args, limit=2)
        image = eb.raw_image(data)
        names, offset = eb.raw_layout(image, 18)
        self.assertEqual(names, eb.decode(data)[0])
        self.assertEqual(offset, 128)
        self.assertEqual(image[offset:], b"".join(self.assets[k] for k in order))
        for bad in (image[:-1], image+b"x", image[:40]+b"x"+image[41:],
                    image[:-1]+bytes([image[-1]^1]), data):
            with self.assertRaises(ValueError):
                eb.raw_layout(bad, 18)
        with self.assertRaises(ValueError):
            eb.raw_layout(image, 17)

    def test_zero_pattern_is_present(self):
        names = {2312: [0]*4, 3920: [0xffff, 0, 0, 0]}
        spans = [(2304, 2319), (3920, 3921)]
        table, present = eb.indexed_names(names, spans)
        self.assertEqual(present, bytes([0, 1, 1]))
        self.assertEqual(table, bytes(128) + b"\xff\xff" + bytes(14))
        for bad in ([], [(2304, 2319)], [(2304, 3920), (3920, 3921)]):
            with self.assertRaises(ValueError):
                eb.indexed_names(names, bad)
        for bad in ([0]*3, [65536]*4, [-1]*4):
            with self.assertRaises(ValueError):
                eb.indexed_names({2312: bad}, spans)

    def test_tiered_source_order_and_shared_boundary(self):
        table = {**self.table, 14: [(1, 1), (4, 2), (5, 0), (3, 3)]}
        raw, order, shared = eb.tiered_image(self.assets, table, {0: 17})
        self.assertEqual((order, shared), ([2, 4, 5, 1, 3], 3))
        names, offset = eb.raw_layout(raw, 18)
        self.assertEqual(raw[offset:], b"".join(self.assets[k] for k in order))
        self.assertEqual(names[13], [0xa011, 0x4000, 0xc003, 4])
        self.assertEqual(names[14], [0x4003, 0x8001, 2, 0xc004])
        with self.assertRaisesRegex(ValueError, "unreferenced"):
            eb.tiered_image(self.assets, self.table, {0: 17})
