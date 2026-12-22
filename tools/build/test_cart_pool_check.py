import struct
from pathlib import Path
import tempfile
import unittest
from cart_pool_check import BASE, SIZE, check_link, check_pool, linked_sections


class TestPool(unittest.TestCase):
    def test_final_elf_and_cart(self):
        cart = bytearray(SIZE)
        struct.pack_into(">II", cart, 0, 0x4d564152, 1)
        struct.pack_into(">III", cart, 38*4, 1, BASE+4096, 1)
        struct.pack_into(">H", cart, 4096, 211)
        names = b"\0.cart2\0.shstrtab\0"
        raw = bytearray(52 + 3*40)
        raw[:6] = b"\x7fELF\x01\x02"
        struct.pack_into(">HH", raw, 16, 2, 42)
        struct.pack_into(">I", raw, 32, 52)
        struct.pack_into(">3H", raw, 46, 40, 3, 2)
        struct.pack_into(">6I", raw, 92, 1, 1, 2, BASE+0xd2900, len(raw), 4)
        struct.pack_into(">6I", raw, 132, 8, 3, 0, 0, len(raw)+4, len(names))
        raw.extend(struct.pack(">I", 0x6019130) + names)
        with tempfile.TemporaryDirectory() as folder:
            elf = Path(folder) / "test.elf"
            elf.write_bytes(raw)
            struct.pack_into(">I", cart, 0xd2900, 0x601912c)
            with self.assertRaisesRegex(ValueError, "cart2 differs"):
                check_link(cart, BASE, elf)
            struct.pack_into(">I", cart, 0xd2900, 0x6019130)
            self.assertEqual(check_link(cart, BASE, elf), (1, 1))

    def test_direct_target_outside_dispatch(self):
        cart = bytearray(SIZE)
        struct.pack_into(">II", cart, 0, 0x4d564152, 1)
        struct.pack_into(">III", cart, 38*4, 2, BASE+4096, 1)
        struct.pack_into(">HH", cart, 4096, 211, 213)
        rows = [dict(name=name, addr=BASE+offset, off=i*4, size=4, type=1, flags=2)
                for i, (name, offset) in enumerate(
                    [(".cart0", 0x60000), (".cartin", 0xd1e00), (".cart2", 0xd2900)])]
        raw = struct.pack(">III", 0x6019130, 0xaaaa, 0xbbbb)
        sections = linked_sections(raw, rows)
        for addr, data in sections.values():
            cart[addr-BASE:addr-BASE+4] = data
        self.assertEqual(check_pool(cart, BASE, sections), (2, 1))
        for name, (addr, data) in sections.items():
            with self.subTest(bank=name), self.assertRaisesRegex(ValueError, "differs"):
                cart[addr-BASE] ^= 1
                check_pool(cart, BASE, sections)
            cart[addr-BASE:addr-BASE+4] = data

        for change in (dict(name=".cart0"), dict(addr=BASE+0x60002), dict(type=8),
                       dict(off=9), dict(name=".other"), dict(flags=0), dict(addr=BASE-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                linked_sections(raw, rows[:2] + [dict(rows[2], **change)])

    def test_relink(self):
        cart = bytearray(SIZE)
        struct.pack_into(">II", cart, 0, 0x4d564152, 1)
        struct.pack_into(">III", cart, 38*4, 2, BASE+4096, 1)
        struct.pack_into(">HH", cart, 4096, 211, 213)
        def check(n):
            return check_pool(cart, BASE, {".cartin": (BASE+0xd2080, bytes(n))})
        self.assertEqual(check(0xf80), (2, 1))
        with self.assertRaisesRegex(ValueError, "page 211"):
            check(0xf81)
        with self.assertRaisesRegex(ValueError, "page 211"):
            check(0xcf4+0x580)
        cart[0xd2080] = 1
        with self.assertRaisesRegex(ValueError, "differs"):
            check(1)
        struct.pack_into(">HH", cart, 4096, 211, 211)
        with self.assertRaisesRegex(ValueError, "pool pages"):
            check(1)
