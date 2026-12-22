import struct
import unittest

from check_rompg import check


class BootMapTests(unittest.TestCase):
    def setUp(self):
        self.table = struct.pack("<1024i", -64, *([0] * 1023))
        self.ptr = struct.pack("<1024I", 0x023fffc0, *([0x02400000] * 1023))
        self.marks = bytes([1]) + bytes(1023)
        self.data = bytes(range(4)) + bytes(4194300)
        self.cart = bytes(reversed(range(4))) + bytes(4092)

    def test_negative_base_and_shared_pointers(self):
        self.assertEqual(check(self.table, self.table, self.ptr, self.marks,
                               self.data, self.cart), 1)

    def test_stale_page_zero_even_with_correct_table(self):
        with self.assertRaisesRegex(ValueError, "live ROMPG differs at page 0"):
            check(self.table, self.table, self.ptr[4:] + self.ptr[-4:],
                  self.marks, self.data, self.cart)

    def test_incorrect_bases_and_bytes(self):
        inputs = [self.table, self.table, self.ptr, self.marks, self.data, self.cart]
        for index, invalid, match in (
                (0, bytes(4095), "1024 words"), (1, bytes(4096), "linked base"),
                (0, b"\x01" + self.table[1:], "invalid base"),
                (3, bytes(1024), "page map"), (3, bytes([2]) * 1024, "page map"),
                (5, self.cart[:-4], "length"), (5, self.data[:4096], "packed bytes")):
            with self.subTest(index=index, match=match):
                trial = inputs.copy()
                trial[index] = invalid
                with self.assertRaisesRegex(ValueError, match):
                    check(*trial)
