import struct
import unittest

import roster_plan as rp


def opening(team=(18, 36, 38, 40), helpers=(16, 56), stage=3):
    ram = bytearray(65536)
    struct.pack_into(">4H", ram, 0x40b0, *team)
    struct.pack_into(">2H", ram, 0x40d8, *helpers)
    ram[0x4113] = stage
    return ram


class RosterPlanTest(unittest.TestCase):
    def test_selection_never_reads_input_or_route(self):
        for partner, profile in [(2, rp.OPENING), (40, rp.COMBINED)]:
            ram = opening((18, 36, 38, partner))
            self.assertIs(rp.select(ram), profile)
            ram[:4096] = b"x"*4096
            self.assertEqual(rp.report({"ram0.bin": ram}.__getitem__)["layout"], profile.layout)

    def test_mismatch_is_stock(self):
        for ram in (opening(stage=0), opening(stage=4), opening(helpers=(56, 16)),
                    opening(helpers=(16, 0)), opening((18, 36, 40, 38)),
                    opening((36, 18, 38, 40)), opening((18, 36, 38, 42)),
                    opening((18, 36, 38, 0x102)), bytearray(65536)):
            self.assertIsNone(rp.select(ram))
            self.assertEqual(rp.report({"ram0.bin": ram}.__getitem__)["layout"], "stock")
        with self.assertRaises(ValueError):
            rp.select(bytes(65535))

    def test_recheck_before_stage_read(self):
        kw = dict(ram=opening(), profile=rp.COMBINED, registered=[63, 18, 38],
                  top=220160, stage_entry=51, free_pool=set(range(620, 638)), free_arena=54272)
        self.assertTrue(rp.admit(**kw))
        for name, value in (("ram", opening((18, 36, 38, 2))), ("profile", rp.OPENING),
                            ("profile", None), ("registered", [63, 38, 18]),
                            ("registered", [63, 18, 38, 51]), ("stage_entry", 48),
                            ("top", 220161), ("free_arena", 54271), ("free_pool", range(620, 637))):
            self.assertFalse(rp.admit(**{**kw, name: value}))

    def test_no_credit_for_split_range(self):
        history = ({8, 9, 10, 11}, [(8*64+62, 4), (10*64, 2)], [(11*64, 1)], {})
        result = rp.coverage(([[8]], {9, 10}), history)
        self.assertEqual(result["uncovered"], 1)
        self.assertEqual(result["sources"], dict(split=1, packed=1, absent=1))
        result = rp.coverage(([[8, 9]], {9, 10}), history)
        self.assertEqual(result["sources"]["direct"], 1)

    def test_reject_wrong_bank_before_pack(self):
        with self.assertRaisesRegex(ValueError, "precomputed"):
            rp.verify(rp.OPENING, [[], [], [], list(range(484))], set(), b"", None)

    def test_reject_bank_on_stock_match_without_reading_transfer_log(self):
        with self.assertRaisesRegex(ValueError, "stock match"):
            rp.verify_delivery({"ram0.bin": opening(stage=0)}.__getitem__)


if __name__ == "__main__":
    unittest.main()
