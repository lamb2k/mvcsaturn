import struct
import unittest
from preload_plan import BASE, boundary_table, screen
from test_fill_replay import initial, event


class Preload(unittest.TestCase):
    def test_boundary_words_use_sector_stride(self):
        program = bytearray(0x400000)
        romd = bytearray(1024 * 6144)
        program[4158:4162] = romd[6206:6210] = b"abcd"
        program[62:66] = romd[62:66] = b"1234"
        self.assertEqual(boundary_table(program, romd, [4158, 62, 62], 12),
                         (struct.pack(">HH", 0, 64), b"1234abcd"))
        with self.assertRaisesRegex(ValueError, "budget"):
            boundary_table(program, romd, [4158, 62], 11)
        with self.assertRaisesRegex(ValueError, "invalid boundary"):
            boundary_table(program, romd, [4094], 6)
        romd[6209] ^= 1
        with self.assertRaisesRegex(ValueError, "mismatch"):
            boundary_table(program, romd, [4158], 6)

    trace = event(1, 0, 2, 0, 0) + event(0, 0, 0, 0, 2048)
    allow = bytes(524288)

    def test_page_and_sector_rounding(self):
        self.assertEqual(screen(initial(), self.trace, [0, 1, 64], self.allow),
                         dict(payload=256, sectors=1, spare_bytes=BASE*64-5632,
                              extra_tables=2, original_fills=1, modeled_fills=0))

    def test_owned(self):
        for mapping in (1, BASE+1):
            buf = bytearray(initial())
            struct.pack_into("<I", buf, (58+64)*4, mapping)
            with self.assertRaisesRegex(ValueError, "occupied"):
                screen(buf, self.trace, [64], self.allow)
        with self.assertRaisesRegex(ValueError, "occupied"):
            screen(initial(), self.trace, [0], bytes([1])+self.allow[1:])

    def test_reserves(self):
        for index, value in [(2, BASE*64-5632+64), (4, 256)]:
            buf = bytearray(initial())
            struct.pack_into("<I", buf, 4*index, value)
            with self.assertRaisesRegex(ValueError, "insufficient"):
                screen(buf, self.trace, [0], self.allow)

    def test_input(self):
        for keys in [[], [0, 0], [1, 0], [-1], [65536]]:
            with self.assertRaises(ValueError):
                screen(initial(), self.trace, keys, self.allow)
        with self.assertRaisesRegex(ValueError, "missing fill"):
            screen(initial(), self.trace[:28], [0], self.allow)
