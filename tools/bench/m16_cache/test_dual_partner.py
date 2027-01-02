import os
from pathlib import Path
import struct
import unittest

from dual_partner import addresses, install
from sparse_replay import PREFIX, Reader, bank


class SharedLayoutTest(unittest.TestCase):
    def test_scratch_boundary(self):
        pages, used = bank([(0, 0xffffffff, bytes(1628))], "shared")
        self.assertEqual(used, 2048)
        pages[-2][0] = 9
        self.assertEqual(pages[0][2048], 9)
        with self.assertRaises(ValueError):
            bank([(0, 0xffffffff, bytes(1629))], "shared")

    def test_disjoint_code_and_arena(self):
        blocks = [(i, 0xffffffff, bytes([i+1])*2048) for i in range(40)]
        pages, _ = bank(blocks, "shared")
        raw = install(pages, bytes([99])*1792)
        self.assertEqual(len(raw), 23*4096)
        self.assertEqual(list(struct.unpack_from(">23I", raw, 16)), addresses())
        self.assertEqual(addresses()[16:18], [0x0274f000, 0x027f4000])
        self.assertEqual(addresses()[-3:], [0x027f7000, 0x027f7800, 0x027f8000])
        self.assertEqual(raw[17*4096:18*4096], bytes([99])*1792+bytes(2304))
        self.assertEqual(raw[18*4096:22*4096], b"".join(pages[17:21]))
        self.assertFalse(any(raw[-6144:]))
        with self.assertRaises(ValueError):
            install(pages, bytes(1793))
        pages[-2][-1] = 1
        with self.assertRaises(ValueError):
            install(pages, bytes(100))


@unittest.skipUnless(os.environ.get("M16_SHARED_LIB"), "Set M16_SHARED_LIB to the version 5 reader")
class SharedReaderTest(unittest.TestCase):
    path = Path(os.environ.get("M16_SHARED_LIB", "."))

    def test_full_decode_scratch_and_interrupt(self):
        blocks = [(i, 0xffffffff, bytes([0, i+6]+[248, 0, 255]*7+[248, 0, 118]))
                  for i in range(2)]
        pages, _ = bank(blocks, "shared")
        before = pages[0][PREFIX:2048]
        reader = Reader(self.path, pages)
        self.assertEqual(reader.get(2046, 4), bytes([6, 6, 7, 7]))
        self.assertIsNone(reader.get(0, 1, 1))
        self.assertEqual(pages[0][PREFIX:2048], before)
        self.assertEqual(pages[0][2048:], bytes([7])*2048)
        self.assertEqual(int.from_bytes(pages[0][12:16], "big"), 2)

    def test_fail_closed(self):
        blocks = [(0, 1, bytes(64))]
        pages, _ = bank(blocks, "shared")
        with self.assertRaises(ValueError):
            Reader(self.path, [pages[0], bytearray(2048), pages[-1]])
        reader = Reader(self.path, pages)
        struct.pack_into(">H", pages[0], PREFIX+6, 500)
        self.assertIsNone(reader.get(0, 1))
        old, _ = bank(blocks, "main")
        self.assertIsNone(Reader(self.path, old).get(0, 1))
        if os.environ.get("M16_MAIN_LIB"):
            new, _ = bank(blocks, "shared")
            self.assertIsNone(Reader(Path(os.environ["M16_MAIN_LIB"]), new).get(0, 1))
