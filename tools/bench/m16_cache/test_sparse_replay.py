import ctypes as ct
import os
from pathlib import Path
import struct
import unittest

from sparse_replay import ENTRY, PREFIX, Reader, bank, select


class SparseLayoutTest(unittest.TestCase):
    def test_main_cache_uses_only_free_tail(self):
        pages, used = bank([(1, 31, bytes(320))], "main")
        self.assertEqual((len(pages), used, len(pages[-1])), (3, 740, 3328))
        pages[-1][0] = 99
        self.assertEqual(pages[0][768], 99)
        self.assertFalse(any(pages[0][420:768]))
        with self.assertRaises(ValueError):
            bank([(1, 63, bytes(384))], "main")

    def test_sorted_directory_and_alignment(self):
        pages, used = bank([(3, 1, bytes(64)), (1, 2, bytes(64)), (2, 1, bytes(64))])
        self.assertEqual(len(pages), 2)
        self.assertEqual(used, 440+192)
        for i in range(3):
            group, _, offset, size = ENTRY.unpack_from(pages[0], PREFIX+10*i)
            self.assertEqual((group, offset*4, size), (i+1, 440+64*i, 64))

    def test_invalid_groups(self):
        block = 1, 1, bytes(64)
        for blocks in ([block, block], [(0, 0, bytes(1))], [(1, 1, bytes(65))],
                       [(i, 1, bytes(64)) for i in range(382)],
                       [(i, 0xffffffff, bytes(2048)) for i in range(63)]):
            with self.assertRaises(ValueError):
                bank(blocks)

    def test_last_writer_and_partial_crossing(self):
        tables = [[10, 11, 12, 13], [11]]
        samples = [(64*i+63, 2) for i in (10, 12, 13)]
        trace = ({10, 11, 12, 13, 14}, samples, [], {})
        self.assertEqual(select(tables, [trace]), {10, 11, 13, 14})
        self.assertEqual(select(tables, [({12}, [], [(768, 1)], {})]), {12})
        with self.assertRaises(ValueError):
            select([], [({0x5500}, [], [], {})])


@unittest.skipUnless(os.environ.get("M16_MAIN_LIB"), "Set M16_MAIN_LIB to the main-only reader")
class MainCacheTest(unittest.TestCase):
    def test_all_sets_wrap_and_cross(self):
        path = Path(os.environ["M16_MAIN_LIB"]).resolve()
        # Four groups pack in two pages with room for just one smaller group.
        blocks = [(i, (1<<28)-1, bytes([i])*1792) for i in range(4)]
        blocks += [(i, 0xff, bytes([i])*512) for i in range(4, 6)]
        pages, _ = bank(blocks, "main")
        before = bytes(pages[-3][:768])
        reader = Reader(path, pages)
        for i in (0, 1, 2, 3, 3, 2, 1, 0):
            for j in range(27):
                self.assertEqual(reader.get(2048*i+64*j+62, 4), bytes([i])*4)
        self.assertIsNone(reader.get(0, 1, 1))
        self.assertIsNone(reader.get(1790, 4))
        self.assertEqual(bytes(pages[-3][:768]), before)
        self.assertFalse(any(pages[-1][3272:]))
        old, _ = bank([(1, 1, bytes(64))], "tail")
        self.assertIsNone(Reader(path, old).get(2048, 1))


@unittest.skipUnless(os.environ.get("M16_PAIR_LIB"), "Set M16_PAIR_LIB to the counted paired reader")
class PairedCacheTest(unittest.TestCase):
    def reader(self, blocks):
        pages, _ = bank(blocks, "main")
        self.head = pages[0]
        return Reader(Path(os.environ["M16_PAIR_LIB"]).resolve(), pages)

    def expansions(self):
        return int.from_bytes(self.head[12:16], "big")

    def test_alternation_then_replace_least_recent_group(self):
        # Six distinct units per group. Access fresh units to bypass the line cache.
        blocks = [(i, 63, bytes([0, i+10, 248, 0, 255, 248, 0, 92])) for i in range(3)]
        r = self.reader(blocks)
        for group, offset, expected in [(0, 0, 1), (1, 0, 2), (0, 1, 2), (2, 0, 3),
                                        (0, 2, 3), (1, 1, 4)]:
            self.assertEqual(r.get(2048*group+64*offset, 64), bytes([group+10])*64)
            self.assertEqual(self.expansions(), expected)
        self.assertIsNone(r.get(0, 1, 1))
        self.assertEqual(self.expansions(), 4)

    def test_failed_decode_invalidates_victim_and_preserves_prior_output(self):
        r = self.reader([(0, 3, bytes([0, 11, 248, 0, 109])),
                         (1, 3, bytes([0, 22, 248, 0, 109])),
                         (2, 1, bytes([0, 33, 248]))])
        self.assertEqual(r.get(0, 1), bytes([11]))
        self.assertEqual(r.get(2048, 1), bytes([22]))
        self.assertIsNone(r.get(4096, 1))
        self.assertEqual(ct.string_at(r.base+144, 1), bytes([22]))
        self.assertEqual(r.get(64, 1), bytes([11]))
        self.assertEqual(self.expansions(), 3)

    def test_crossing_full_groups(self):
        blocks = [(i, 0xffffffff, bytes([0, i+6]+[248, 0, 255]*7+[248, 0, 118]))
                  for i in range(2)]
        r = self.reader(blocks)
        self.assertEqual(r.get(2046, 4), bytes([6, 6, 7, 7]))
        self.assertEqual(r.get(0, 64), bytes([6])*64)
        self.assertEqual(r.get(4032, 64), bytes([7])*64)
        self.assertEqual(self.expansions(), 2)


@unittest.skipUnless(os.environ.get("M16_SPARSE_LIB"), "Set M16_SPARSE_LIB to the host reader")
class NativeReadTest(unittest.TestCase):
    def reader(self, blocks, cache=False):
        pages, _ = bank(blocks, cache)
        return Reader(Path(os.environ["M16_SPARSE_LIB"]).resolve(), pages)

    def test_cache_eviction_and_context_isolation(self):
        # Distinct keys mapping to the same set. Exercise both FIFO lengths.
        keys = [k for k in range(512) if (k ^ (k >> 5)) & 7 == 0][:10]
        blocks = []
        for group in sorted({k//32 for k in keys}):
            members = [k for k in keys if k//32 == group]
            blocks.append((group, sum(1 << (k%32) for k in members),
                           b"".join(bytes([k])*64 for k in members)))
        r = self.reader(blocks, True)
        for k in keys+keys[::-1]:
            self.assertEqual(r.get(k*64, 64), bytes([k])*64)
            for other in keys:
                self.assertEqual(r.get(other*64, 64, 1), bytes([other])*64)
            self.assertIsNone(r.get(k*64+63, 2))
            self.assertEqual(ct.string_at(r.base+144, 64), bytes([k])*64)

    def test_cached_compressed_and_last_key(self):
        r = self.reader([(2047, 1 << 31, bytes([0, 75, 248, 0, 45])),
                         (0, 1, bytes([0, 11, 248, 0, 45]))], True)
        for _ in range(3):
            self.assertEqual(r.get(4194300, 4), b"KKKK")
            self.assertEqual(r.get(0, 1), b"\x0b")

    def test_tail_cache_bounds(self):
        pages, _ = bank([(0, 0xffffffff, bytes(range(256))*8)], "tail")
        self.assertEqual(len(pages[-1]), 1792)
        guarded = bytearray([51])*16 + pages[-1] + bytearray([37])*16
        pages[-1] = memoryview(guarded)[16:-16]
        r = Reader(Path(os.environ["M16_SPARSE_LIB"]).resolve(), pages)
        for context in (0, 1):
            for k in list(range(32))*2:
                a = k*64+4
                self.assertEqual(r.get(a, 4, context), bytes(range(a%256, a%256+4)))
        self.assertEqual(guarded[:16], bytes([51])*16)
        self.assertEqual(guarded[-16:], bytes([37])*16)
        self.assertFalse(any(pages[-1][1640:]))

    def test_crossing_and_interrupt(self):
        # Two distinct compressed groups on either side of a 4 KiB boundary.
        r = self.reader([(1, 1 << 31, bytes([0, 45, 248, 0, 45])),
                         (2, 1, bytes([0, 89, 248, 0, 45]))])
        for n in range(1, 65):
            for left in range(1, n+1):
                a = 4096-left
                expected = bytes([45])*left + bytes([89])*(n-left)
                self.assertEqual(r.get(a, n), expected)
                self.assertEqual(r.get(4096, 64, 1), bytes([89])*64)
                self.assertEqual(ct.string_at(r.base+144+a%4, n), expected)

    def test_miss_keeps_previous_result(self):
        r = self.reader([(0, 3, bytes(range(128)))])
        self.assertEqual(r.get(12, 64), bytes(range(12, 76)))
        for address, size in [(127, 2), (0, 65), (1, 0), (4194303, 2), (2048, 3)]:
            self.assertIsNone(r.get(address, size))
        self.assertIsNone(r.get(10, 2, 2))
        self.assertEqual(ct.string_at(r.base+144, 64), bytes(range(12, 76)))

    def test_missing_key_in_same_group_and_title(self):
        r = self.reader([(0, 5, bytes(range(128))), (0x5500//32, 1, bytes(64))])
        self.assertEqual(r.get(128, 4), bytes(range(64, 68)))
        self.assertIsNone(r.get(64, 1))
        self.assertIsNone(r.get(63, 2))
        self.assertIsNone(r.get(0x5500*64, 4))

    def test_corrupt_payload_and_offset(self):
        for payload in (b"\x80", b"\x80\0", b"\0\1\xf8\0", b"\0\1\xf8\0\xff",
                        b"\x02\x02", b"\0\0"):
            r = self.reader([(0, 1, payload)])
            self.assertIsNone(r.get(0, 4))
        r = self.reader([(0, 1, bytes(64))])
        for bad in (0, 1023, 1024):
            struct.pack_into(">H", r.buffers[0], PREFIX+6, bad)
            self.assertIsNone(r.get(0, 4))

    def test_bad_decode_invalidates_tag(self):
        r = self.reader([(0, 1, bytes([0, 17, 248, 0, 45])),
                         (1, 1, bytes([0, 99, 128, 4]))])
        self.assertEqual(r.get(0, 4), bytes([17])*4)
        self.assertIsNone(r.get(2048, 4))
        self.assertEqual(r.get(0, 4), bytes([17])*4)
