import os
from pathlib import Path
import struct
import unittest

from dual_partner import addresses, check_reservation, frequent, install, placement
from sparse_replay import PREFIX, Reader, bank


@unittest.skipUnless(os.environ.get("M16_BORROW_LIB"), "Set M16_BORROW_LIB to the borrowed-line reader")
class BorrowTest(unittest.TestCase):
    def test_whole_lines_only(self):
        pages, _ = bank([(0, 3, bytes(range(128)))], "shared")
        reader = Reader(Path(os.environ["M16_BORROW_LIB"]), pages, borrow=True)
        pages[0][144:208] = bytes([177])*64
        self.assertEqual(reader.get(64, 64), bytes(range(64, 128)))
        self.assertEqual(reader.slot, 6)
        self.assertEqual(pages[0][144:208], bytes([177])*64)
        self.assertIsNone(reader.get(0, 64, 1))
        self.assertEqual(reader.get(63, 64), bytes(range(63, 127)))
        self.assertIsNone(reader.slot)
        self.assertEqual(reader.get(0, 63), bytes(range(63)))
        before = pages[0][144:212]
        self.assertIsNone(reader.get(127, 2))
        self.assertEqual(pages[0][144:212], before)
        with self.assertRaisesRegex(ValueError, "Wrong return"):
            Reader(Path(os.environ["M16_BORROW_LIB"]), pages).get(0, 64)


class PlacementTest(unittest.TestCase):
    def test_pins_consume_capacity_and_page_budget_first(self):
        traces = [(set(), [], [(8192, 1)]*4+[(4096, 1)]*2+[(64, 1)], {})]
        self.assertEqual(placement(traces, {128, 64, 1}, {0}, {65}, 2, 2), {65, 64})
        self.assertEqual(placement(traces, {128, 64, 1}, {0}, set(), 2, 2), {128, 1})
        for pins in ({0}, {1}, {2, 3, 4}, {65, 129}):
            with self.assertRaises(ValueError):
                placement(traces, {128, 64, 1}, {0}, pins, 2, 2)

    def test_partial_plan_is_rejected(self):
        with self.assertRaises(ValueError):
            placement([(set(), [], [(64, 1)], {})], {1}, {0}, {2}, 3, 1)

    def test_sampled_crossings_cannot_be_cut(self):
        traces = [(set(), [(127, 2), (191, 4)], [(64, 1)]*9+[(256, 4)], {})]
        self.assertEqual(frequent(traces, {1, 2, 3, 4}, set(), 3, 1), {1, 2, 3})
        self.assertEqual(frequent(traces, {1, 2, 3, 4}, set(), 2, 1), {4})
        self.assertEqual(frequent(traces, {1, 2, 3, 4}, {2}, 3, 1), {4})

    def test_fills_per_slot_then_key(self):
        traces = [(set(), [], [(127, 4)]*3+[(256, 1)]*2+[(192, 1)]*2, {})]
        self.assertEqual(frequent(traces, {1, 2, 3, 4}, set(), 2, 1), {3, 4})
        self.assertEqual(frequent(traces, {1, 2, 3, 4}, set(), 1, 1), {3})

    def test_new_page_and_invalid_read(self):
        traces = [(set(), [], [(4096, 1)]*3+[(64, 1)], {})]
        self.assertEqual(frequent(traces, {1, 64}, {0}, 2, 1), {1})
        self.assertEqual(frequent(traces, {1, 64}, {0}, 2, 2), {1, 64})
        with self.assertRaises(ValueError):
            frequent(traces, {1, 64}, {0}, 2, 0)
        with self.assertRaises(ValueError):
            frequent([(set(), [(0x3fffff, 2)], [], {})], {1}, set(), 1, 1)


class SharedLayoutTest(unittest.TestCase):
    def test_reservation_excludes_program_pages(self):
        owners = bytes(620)+bytes([0xfd])*18+bytes(53)
        check_reservation({619, 638}, owners, 274432)
        for args in [({620}, owners, 274432), ({637}, owners, 274432),
                     (set(), owners, 252160), (set(), bytes(691), 274432)]:
            with self.assertRaises(ValueError):
                check_reservation(*args)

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
