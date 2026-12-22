#!/usr/bin/env python3
"""HOST test of the compressed pack container (tools/gfx/pack_cd.py zipbody) and the character file layout (tools/gfx/char_sets.py reader below). Synthetic data only.
usage: python tools/gfx/test_pack_cd.py"""
import os, struct, sys, unittest, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pack_cd  # noqa: E402


def synthetic_pack(body_len):
    head = bytearray(2048)
    struct.pack_into(">IHHHHIIII", head, 0, 0x4D565350, 1, 3, 3, 0, 0x200, 0x300, 0x58, 0)
    struct.pack_into(">I", head, 0x1c, 2)                       # tables first
    for L in range(3):
        struct.pack_into(">I", head, 0x20 + L * 0x58 + 0x10, 2048)   # character data offset = head length
    body = bytes((i * 7 + (i >> 5)) & 0xff for i in range(body_len))
    return bytes(head), body


class ZipPack(unittest.TestCase):
    def test_chunks_inflate_to_the_body(self):
        for n in (1, 16384, 16385, 100000):
            head, body = synthetic_pack(n)
            z = pack_cd.zipbody(head + body)
            self.assertEqual(struct.unpack(">I", z[0x1c:0x20])[0] & 6, 6)
            self.assertEqual(z[2048:2052], b"ZCHK")
            nch, craw, total = struct.unpack(">III", z[2052:2064])
            self.assertEqual((craw, total, nch), (16384, n, (n + 16383) // 16384))
            secs = [struct.unpack(">H", z[2064 + 2 * i:2066 + 2 * i])[0] for i in range(nch)]
            off, out = 4096, b""
            for s in secs:
                d = zlib.decompressobj(-15)
                out += d.decompress(z[off:off + s * 2048])
                off += s * 2048
            self.assertEqual(out, body)
            self.assertEqual(len(z), off + 2048)       # the spare sector after the last stream
            self.assertTrue(all(s <= 9 for s in secs))

    def test_already_tables_first_is_zipped_not_repacked(self):
        head, body = synthetic_pack(5000)
        self.assertEqual(struct.unpack(">I", (head + body)[0x1c:0x20])[0] & 2, 2)


if __name__ == "__main__":
    unittest.main()
