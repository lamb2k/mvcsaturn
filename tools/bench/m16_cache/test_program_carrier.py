import random
import struct
import unittest
from unittest.mock import patch

import program_carrier as pc
from ovl_sums import seal


def sealed(block):
    struct.pack_into(">I", block, 0, pc.block_sum(block[4:]))
    return bytes(block)


def directory(raw):
    data = bytearray((pc.SECTOR+pc.COUNT)*pc.PAGE)
    data[:8] = b"OVLE\0\0\0\xf0"
    for index in range(240):
        struct.pack_into(">4H", data, 8+8*index, 0, index+2, 0, 16)
    checksum = pc.total(raw)
    struct.pack_into(">4H", data, 8+8*pc.GROUP,
                     checksum >> 16, pc.SECTOR, checksum & 65535, len(raw))
    struct.pack_into(">I", data, 4092, seal(data))
    data[pc.SECTOR*pc.PAGE:pc.SECTOR*pc.PAGE+len(raw)] = raw
    return bytes(data)


class CarrierTest(unittest.TestCase):
    def test_only_empty_adapter_tail(self):
        start = pc.TAIL+pc.PACKET_BYTES
        packet = bytearray(8192)
        struct.pack_into(">4H", packet, 4, 1, 0, 0x2442, 3)
        struct.pack_into(">4sHH", packet, pc.TAIL, b"PG01", 1, pc.PACKET_BYTES-pc.HEADER)
        before = sealed(packet)
        out = pc.with_adapter(before, b"ab")
        self.assertEqual(out[4:start], before[4:start])
        self.assertEqual(out[start:start+2], b"ab")
        self.assertEqual(pc.PACKET_TARGET+pc.PACKET_BYTES, 0x202384e4)
        for block, code in [(out, b"ab"), (before, b""), (before, b"abc"),
                            (before, bytes(1278))]:
            with self.assertRaises(ValueError):
                pc.with_adapter(block, code)

    @classmethod
    def setUpClass(cls):
        first = random.Random(19).randbytes(2048)
        raw = bytearray(first+(bytes(range(256))*22)[:pc.LENGTH-2048])
        struct.pack_into(">HHI", raw, pc.LENGTH-8, 2048, 1, 2096)
        struct.pack_into(">H", raw, 2048, 8)
        cls.raw = bytes(raw)
        cls.ovl = directory(raw)
        block = bytearray(8192)
        struct.pack_into(">4H", block, 4, 1, 0, 0x2442, 3)
        block[12:pc.TAIL] = bytes(range(256))*3
        cls.romd = bytes(pc.AT)+sealed(block)+b"suffix"
        cls.block = pc.build(cls.ovl, cls.romd)

    def test_attachment_and_restore(self):
        original = bytearray(self.romd)
        image = pc.attach(self.ovl, original)
        self.assertEqual(original, self.romd)
        self.assertEqual(image, self.romd[:pc.AT]+self.block+b"suffix")
        self.assertEqual(pc.restore(self.ovl, self.romd, self.block), self.raw)
        self.assertEqual(struct.unpack_from(">HH", self.block, pc.TAIL+16), (499, 2048))
        with self.assertRaises(ValueError):
            pc.attach(self.ovl, image)

    def test_resealed_corruption(self):
        for at in (12, pc.TAIL, pc.TAIL+5, pc.TAIL+7, pc.TAIL+9, pc.TAIL+11,
                   pc.TAIL+13, pc.TAIL+17, pc.TAIL+19, pc.TAIL+20, 8191):
            with self.subTest(at=at), self.assertRaises(ValueError):
                changed = bytearray(self.block)
                changed[at] ^= 1
                pc.restore(self.ovl, self.romd, sealed(changed))

    def test_truncation(self):
        for n in (0, 4, pc.TAIL, 8191):
            with self.assertRaises(ValueError):
                pc.restore(self.ovl, self.romd, self.block[:n])

    def test_alias_and_checksum(self):
        for at in (10+8*58, 2*2048-1, pc.SECTOR*2048, len(self.ovl)-1):
            changed = bytearray(self.ovl)
            changed[at] ^= 1
            with self.assertRaises(ValueError):
                pc.source(changed)
        changed = bytearray(self.ovl)
        struct.pack_into(">H", changed, 10, 500)
        struct.pack_into(">I", changed, 4092, seal(changed))
        with self.assertRaises(ValueError):
            pc.source(changed)

    def test_incompressible(self):
        with patch.object(pc, "pack", lambda x: x):
            with self.assertRaises(ValueError):
                pc.build(self.ovl, self.romd)

    def test_relocation_boundaries(self):
        fixed, opxa = pc.relocate(self.raw)
        self.assertEqual(opxa, pc.DEST+2096)
        expected = bytearray(self.raw)
        word, = struct.unpack_from(">I", self.raw, 8)
        struct.pack_into(">I", expected, 8, (word+pc.DEST-pc.BASES[0]) & 0xffffffff)
        self.assertEqual(fixed, expected)
        for pos in (1, 2046, 2048):
            changed = bytearray(self.raw)
            struct.pack_into(">H", changed, 2048, pos)
            with self.assertRaises(ValueError):
                pc.relocate(changed)

    @patch.object(pc, "step_records", return_value=(list(range(0, 180, 10)), None))
    def test_opening_before_demand(self, _):
        logs = {"step.tsv": b"", "keep.tsv": b"151 16 load 0 58 41512960 16384",
                "ldchk.tsv": b"1 S read ROMD.BIN 5412 4\n159 S read OVL.BIN 499 4"}
        self.assertEqual(pc.timing(logs.get)["lead"], 150)
        logs["ldchk.tsv"] = logs["ldchk.tsv"].replace(b"1 S ", b"152 S ")
        with self.assertRaises(ValueError):
            pc.timing(logs.get)


if __name__ == "__main__":
    unittest.main()
