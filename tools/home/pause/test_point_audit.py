"""Synthetic point lookup tests. No game assets needed."""
from io import BytesIO
import struct
import unittest
from unittest.mock import Mock

from .point_audit import Counts, Layout, audit, winning_run


LAYOUT = Layout(0, 4, 0xff0200, 128, 1, 0xff0000, 65536)
SLOTS = [LAYOUT.first + i * LAYOUT.stride for i in range(4)]


def record(irq, mode=8, swapped=False, boss=False):
    ram = bytearray(LAYOUT.size)
    struct.pack_into(">H", ram, LAYOUT.mode, mode)
    for side in (0, 1):
        pair = SLOTS[side::2]
        if swapped:
            pair.reverse()
        struct.pack_into(">II", ram, LAYOUT.pointers + 8 * side, *pair)
    for address, actor in zip(SLOTS, [0x10, 0x22 if boss else 0x24, 0x26, 0x2c]):
        ram[address - LAYOUT.base + LAYOUT.actor] = actor
    return irq, (), ram


class PointAudit(unittest.TestCase):
    def test_team_order_and_signed_pointers(self):
        ram = record(0, swapped=True)[2]
        for offset in range(4, 20, 4):
            ram[offset] = 0xff
        self.assertEqual(LAYOUT.side(ram, 0), (2, 0x26))
        self.assertEqual(LAYOUT.side(ram, 1), (3, 0x2c))

    def test_swaps_stop_at_nonfight_and_boss(self):
        rows = [record(0), record(1, swapped=True), record(2, mode=4),
                record(3, boss=True), record(4, swapped=True)]
        self.assertEqual(audit(LAYOUT, rows, 0, 5),
                         [Counts(4, 1, 0, 2), Counts(3, 1, 1, 1)])

    def test_reject_cross_team_alias_high_byte_and_invalid_id(self):
        for offset, value in ((4, SLOTS[1]), (8, SLOTS[0]), (4, 0x11ff0200),
                              (8, SLOTS[2] + 1)):
            ram = record(0)[2]
            struct.pack_into(">I", ram, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                LAYOUT.side(ram, 0)
        for actor in (0, 3, 46):
            ram = record(0)[2]
            ram[0x201] = actor
            with self.assertRaisesRegex(ValueError, "actor"):
                LAYOUT.side(ram, 0)

    def test_reject_order_gaps_wrong_length_and_truncation(self):
        for rows in ([], [record(0)], [record(0), record(2)], [record(0), record(0)],
                     [record(0), (1, (), b"")]):
            with self.assertRaises(ValueError):
                audit(LAYOUT, rows, 0, 2)

    def test_wrong_golden_fails_before_decoding(self):
        path = Mock()
        path.open.return_value = BytesIO(b"VBLK")
        with self.assertRaisesRegex(ValueError, "archived"):
            winning_run(path)
