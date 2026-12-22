import struct
import unittest

import numpy as np

from scroll_layers import composite, exposed_quadrants, foreground, layer, opaque_cells


class BackgroundTests(unittest.TestCase):
    def test_wrap_and_flip(self):
        for index, side, first, last in ((0, 512, 0, 0x3ffc),
                                         (1, 1024, 0x4000, 0x7ffc),
                                         (2, 2048, 0x8000, 0x17ffc)):
            with self.subTest(index=index):
                mem = bytearray(524288)
                struct.pack_into(">I", mem, last, 0xc07f1000)
                struct.pack_into(">I", mem, first, 0x00071004)
                mem[0x20000] = 0x30
                mem[0x20080] = 0x04
                img = layer(mem, index, side - 1, side - 1)
                self.assertEqual(img.shape, (224, 352))
                self.assertEqual(img[0, 0], 127 * 16 + 3)
                self.assertEqual(img[1, 1], 0)
                self.assertEqual(img[1, 2], 7 * 16 + 4)

    def test_occlusion(self):
        layers = [np.full((224, 352), i, dtype=np.uint16) for i in (1, 2, 3)]
        layers[0][0, 1:] = 0
        layers[1][0, 2:] = 0
        layers[2][0, 3:] = 0
        self.assertEqual(composite(layers, [5, 3, 1])[0, :4].tolist(), [1, 2, 3, 0])
        self.assertEqual(composite(layers, [1, 0, 7])[0, :4].tolist(), [3, 3, 3, 0])
        with self.assertRaises(ValueError):
            composite(layers, [8, 0, 0])

    def test_bad_dump(self):
        with self.assertRaises(ValueError):
            layer(b"", 1, 0, 0)

    def test_opaque_subcells(self):
        mem = bytearray(524288)
        mem[0x20000:0x20080] = bytes([0x12]) * 128
        mem[0x20020] = 0x01
        mem[0x20040] = 0x20
        table = opaque_cells(mem)
        self.assertEqual(table[4096:4100].tolist(), [True, False, False, True])
        for index in (0, 1):
            offset = index * 16384
            for flip in range(4):
                name = 4096 | flip << 30
                mem[offset:offset+16384] = struct.pack(">I", name) * 4096
                mask = foreground(mem[:32768], table, index, 509, 1021)
                pixels = layer(mem, index, 509, 1021)
                self.assertFalse(np.any(mask & (pixels == 0)))
                self.assertEqual(mask.sum(), 352 * 224 // (index + 1))

    def test_subblock_flips_and_boundaries(self):
        mem = bytearray(524288)
        mem[0x20000:0x20080] = bytes([0x11]) * 128
        mem[0x20000] = 0x10
        mem[0x2007d] = 0x02
        for index in (0, 1):
            offset = index * 16384
            mem[offset:offset+16384] = b"".join(
                struct.pack(">I", 4096 | (i % 4) << 30) for i in range(4096))
            pixels = layer(mem, index, 1003, 1021) != 0
            prev = np.zeros_like(pixels)
            for block in (8, 4, 2, 1):
                table = opaque_cells(mem, block=block)
                mask = foreground(mem, table, index, 1003, 1021)
                self.assertFalse(np.any(prev & ~mask))
                self.assertFalse(np.any(mask & ~pixels))
                prev = mask
            np.testing.assert_array_equal(mask, pixels)
        with self.assertRaises(ValueError):
            opaque_cells(mem, block=3)

    def test_exposure(self):
        front = np.ones((224, 352), dtype=np.uint16)
        middle = np.zeros_like(front)
        front[0, 0] = front[0, 1] = front[-1, -1] = 0
        middle[0, 1] = 1
        self.assertEqual(exposed_quadrants(front, middle, 15, 15), {0, 7 * 52 + 44})
        self.assertTrue({0, 1, 2, 3} <= exposed_quadrants(front, middle, 15, 15, block=8))
        front.fill(1)
        self.assertFalse(exposed_quadrants(front, middle, 15, 15, block=8))
        with self.assertRaises(ValueError):
            exposed_quadrants(front, middle, 0, 0, block=7)
