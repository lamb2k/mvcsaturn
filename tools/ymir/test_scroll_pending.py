import unittest

import numpy as np

from scroll_pending import pending_views, pending_effects


class PendingTests(unittest.TestCase):
    crop = (0, 0, 0) + (1 << 16,) * 117
    registers = (7, 1542, 0x305, 0x701, 0, 0, 0, 0, 0, 0, 0, 0)

    def setUp(self):
        self.write = (12, 20, 1, 4, 0x1103, 7, 7, 42, 42, 42, 0)
        self.pub = (13, 20, 2, 8, 0, 7, 7, 43, 42, 42, 0)
        self.row = (13, 8, *self.registers, 0)
        self.events = [(self.write, None), (self.pub, self.crop)]

    def test_repeat(self):
        events = self.events + [((14, *self.pub[1:]), self.crop)]
        first, second = pending_views(events, [self.row, (14, *self.row[1:])], bytes(32768))
        self.assertEqual(first[-1][4:8], bytes.fromhex("00001103"))
        self.assertEqual(first[-1], second[-1])
        self.assertEqual(second[2], [])

    def test_corrupt(self):
        for idx in (7, 8, 10):
            event = list(self.write)
            event[idx] += 1
            with self.assertRaises(ValueError):
                list(pending_views([(event, None), self.events[1]], [self.row], bytes(32768)))
        for rows in ([], [self.row, self.row], [(12, *self.row[1:])]):
            with self.assertRaises(ValueError):
                list(pending_views(self.events, rows, bytes(32768)))

    def test_reveal_without_write(self):
        opaque = np.zeros(16384, dtype=bool)
        opaque[0] = True
        mem = bytes(16384) + bytes.fromhex("00000004") * 4096
        def check(pa, pb, rx=0):
            regs = (7, 1542, pa, pb, rx, *self.registers[5:])
            return pending_effects(self.crop, regs, mem, opaque, {1})
        full, visible, bad = check(0x305, 0x701)
        self.assertFalse(bad)
        self.assertEqual(len(full), 308)
        self.assertFalse(visible)
        self.assertEqual(check(0x501, 0x703), (full, full, False))
        self.assertEqual(check(0x301, 0x705), (full, full, False))
        self.assertEqual(check(0x305, 0x701, 1), (full, full, True))
        self.assertEqual(check(0x303, 0x701), (full, full, True))
