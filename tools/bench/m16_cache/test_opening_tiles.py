from pathlib import Path
import struct
import sys
import unittest

from opening_tiles import bundle, install, START, END, CODE, KEYS
from sparse_replay import ENTRY, PREFIX


class OpeningTest(unittest.TestCase):
    def test_fetch_must_point_to_its_own_record(self):
        from opening_tiles import verify_calls
        stream = b"".join(struct.pack("<II", 0xf6000000, key) for key in KEYS)
        rows = ["0 0 1 %d 1 %d" % (key, 0x2274f8d0+132*i) for i, key in enumerate(KEYS)]
        def check(lines):
            return verify_calls({"tile233.tsv": "\n".join(lines).encode(),
                                 "slots.bin": stream}.__getitem__)
        self.assertEqual(check(rows)["served"], 13)
        for bad in (rows[:-1], rows[::-1], [rows[0].replace(str(0x2274f8d0),
                    str(0x2274f8d0+132)), *rows[1:]]):
            with self.assertRaises(ValueError):
                check(bad)

    def test_paired_table_and_escape(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/tools/gfx"))
        try:
            from mvt6_vlc2 import read1, read2
        finally:
            sys.path.pop(0)
        for version, reader, wrong in [(1, read1, read2), (2, read2, read1)]:
            data = bytearray(4096)
            struct.pack_into(">4s15I", data, 0, b"MVT6", 9, 1, 2, 96, 100, 112, 116, 128,
                             1152, 4096, 2, 1, 1, version << 24 | 0x010101, 1024)
            struct.pack_into(">6I", data, 64, 0, 64, 72, 128, 384, 0)
            struct.pack_into(">4I", data, 96, 0x12345678, 42, 2, 0)
            data[112] = 6
            # Each row has a dictionary half followed by an empty half.
            row = bytes([8, 8, 4, 4] if version == 1 else [4, 8, 4, 8])
            data[128:192] = row*16
            data[192:200] = bytes([1, 1, 68, 68, 0, 8, 0, 8] if version == 1
                                  else [68, 1, 68, 1, 8, 0, 8, 0])
            decode = reader(data)
            self.assertEqual(decode(42), struct.pack(">II", 0x12345678, 0)*16)
            self.assertIsNone(decode(43))
            self.assertIsNone(decode(44))
            with self.assertRaises(ValueError):
                wrong(data)

    def test_no_conflicting_or_missing_sources(self):
        def good(k):
            return bytes([k % 250 + 1])*128
        for readers in ([lambda k: None], [good, lambda k: bytes(128)],
                        [lambda k: bytes(127)], [lambda k: bytes(128)]):
            with self.assertRaises(ValueError):
                bundle(KEYS, readers)
        with self.assertRaises(ValueError):
            bundle([1]*13, [good])
        self.assertEqual(bundle(reversed(KEYS), [good, good]), bundle(KEYS, [good, lambda k: None]))

    def test_preserve_payload_and_occupied_tail(self):
        cold = bytearray(23*4096)
        struct.pack_into(">4H", cold, 0, 0x5347, 5, 223, 21)
        ENTRY.pack_into(cold, PREFIX, 1, 1, START//4-1, 4)
        data = bundle(KEYS, [lambda k: b"x"*128])
        out = install(cold, data, b"code")
        self.assertEqual(END-START-len(data), 128)
        self.assertEqual(out[START:START+len(data)], data)
        self.assertEqual(out[CODE:CODE+4], b"code")
        self.assertEqual(out[:START], cold[:START])
        self.assertEqual(out[START+len(data):CODE], cold[START+len(data):CODE])
        self.assertEqual(out[CODE+4:], cold[CODE+4:])
        for pos in (START, CODE):
            cold[pos] = 1
            with self.assertRaises(ValueError):
                install(cold, data, b"code")
            cold[pos] = 0
        ENTRY.pack_into(cold, PREFIX, 1, 1, START//4, 1)
        with self.assertRaises(ValueError):
            install(cold, data, b"code")
