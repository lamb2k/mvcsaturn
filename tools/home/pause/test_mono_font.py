import hashlib
from pathlib import Path
import unittest

from .mono_font import header, pack


def table(*items):
    return "static const Glyph glyphs[] = {\n" + ", ".join(items) + ",\n};"


class MonoFontTest(unittest.TestCase):
    def test_platform_font_matches_original_pause_pixels(self):
        path = Path(__file__).resolve().parents[3] / "saturn/gfx/glyphs.inc"
        packed = pack(path.read_text(encoding="utf-8"))
        self.assertEqual(len(packed), 504)
        self.assertEqual(header(packed).count("{"), 65)
        # MVC2008 private pause header stored two 4-bit palette indices per byte.
        original = bytes(((row >> (shift + 1) & 1) << 4) | (row >> shift & 1)
                         for row in packed for shift in (6, 4, 2, 0))
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         "9e0263b40df974c8f434a0e57b0f737964f5596d9df2684c3d41ac64a1ad5740")

    def test_orientation_and_missing_slots(self):
        glyph = """G('!', "10000", "00001", "11111", "00000", "00000", "00000", "01010")"""
        packed = pack(table(glyph, glyph.replace("!", "_")))
        self.assertEqual(packed[:8], bytes([64, 4, 124, 0, 0, 0, 40, 0]))
        self.assertEqual(packed[-8:], packed[:8])
        self.assertEqual(packed[8:-8], bytes(488))

    def test_refuse_corrupt_glyphs(self):
        good = "G('A', " + ", ".join(['"00001"'] * 7) + ")"
        for source in ("", table(), table(good, good), table(good.replace("A", "a")),
                       table(good.replace("1", "2")), table(good.replace("1", "0")),
                       table(good[:-1]), table(good + good), table(good).replace("};", "")):
            with self.subTest(source=source), self.assertRaises(ValueError):
                pack(source)
        with self.assertRaises(ValueError):
            header(bytes(503))
