import struct
import unittest

from match_stalls import data_reads, peak_window, pressure, programs, program_window, sound_mode, starts
from match_stalls import check_lineup, display_gaps, opening_reuse, paired_windows, windows


class MatchTest(unittest.TestCase):
    def test_opening_candidate_requires_idle_unchanged_alternate(self):
        def picks(change=False, busy=0):
            lines = []
            for step, group, slot in [(16, 95, 5), (16, 58, 8), (18, 14, 0), (45, 234, 11)]:
                state = ["0:0:0:0"]*12
                state[8] = f"234:41512960:11093:{busy}"
                state[11] = f"89:41562112:{11102 if change and step == 18 else 11101}:0"
                for side in range(2):
                    lines.append(f"1 {step} pick {side} {group} 1 0 {slot} "+"0 "*8+" ".join(state))
            return "\n".join(lines).encode()
        reads = [dict(update=44, group=234, duration=15, held=14)]
        self.assertEqual(opening_reuse(picks(), reads)["held"], 14)
        self.assertIsNone(opening_reuse(picks(), []))
        self.assertIsNone(opening_reuse(picks(change=True), reads))
        self.assertIsNone(opening_reuse(picks(busy=1), reads))
        with self.assertRaisesRegex(ValueError, "Incomplete opening picks"):
            opening_reuse(picks().split(b"\n", 1)[1], reads)

    def test_identical_registration_different_partner_or_assist(self):
        ram = bytearray(65536)
        struct.pack_into(">4H", ram, 0x40b0, 18, 36, 38, 40)
        struct.pack_into(">2H", ram, 0x40d8, 16, 56)
        ram[0x4113] = 3
        data = {"ram0.bin": ram, "gran67.tsv": b"".join(
            f"1 1 enter {entry} {offset} 1 2 3\n".encode()
            for entry, offset in [(63, 0), (18, 0), (18, 384), (38, 0), (51, 0)])}
        check_lineup(data.__getitem__)
        for i in (0x40b7, 0x40d9, 0x40db, 0x4113):
            original, ram[i] = ram[i], 2
            with self.assertRaisesRegex(ValueError, "Different fighters"):
                check_lineup(data.__getitem__)
            ram[i] = original
        data["gran67.tsv"] = data["gran67.tsv"].replace(b"enter 38", b"enter 40")
        with self.assertRaisesRegex(ValueError, "registered tables"):
            check_lineup(data.__getitem__)

    def test_display_edges_and_busy_fields(self):
        gaps = display_gaps([4, 6, 9, 18, 28, 57, 87], [(5, 10, "cut_music", ())], 2, 91)
        self.assertEqual((gaps["opening"], gaps["trailing"]), (2, 4))
        self.assertEqual(gaps["bins"]["3-9"], dict(count=2, fields=12, drive=4))
        self.assertEqual([v["fields"] for v in gaps["bins"].values()], [2, 12, 39, 30])
        self.assertEqual(sum(v["drive"] for v in gaps["bins"].values()), 5)

    def test_windows_include_carry_cut_and_instant_commands(self):
        a = windows(range(4001), [(499, 501, "first_music", ()), (510, 510, "cut_data", ()),
                                  (520, 530, "repeat_effects", ())])
        b = windows(range(0, 8001, 2), [(1059, 1060, "first_program", ())])
        groups = paired_windows(a, b)
        self.assertEqual(groups["idle"], dict(windows=347, control=3470, trial=6940))
        self.assertEqual(groups["audio"], dict(windows=1, control=10, trial=20))
        self.assertEqual(groups["other"], dict(windows=2, control=20, trial=40))

    def test_data_window(self):
        fields = [10, 12, 14, 16, 18, 20, 24, 30]
        commands = [(12, 20, "first_data", (100, 4)), (18, 21, "cut_data", (104, 3)),
                    (21, 23, "first_music", (90, 1)), (24, 24, "repeat_data", (100, 4)),
                    (30, 34, "first_data", (120, 2))]
        rows = data_reads(commands, fields, 100)
        self.assertEqual([(r["update"], r["sector"]) for r in rows], [(4, 4), (6, 0)])


    def test_crossing_setup_peak(self):
        def frame(f, sample, worst, shown, gap):
            return struct.pack("<18I", f, 0, 0, sample, 0, 0, worst, 0, shown, gap, *([0]*8))
        raw = (frame(1, 0, 0, 1, 0) + frame(2, 1, 1, 2, 0) +
               frame(3, 3, 1, 2, 2) + frame(4, 6, 5, 3, 0) + frame(5, 7, 5, 4, 0))
        fields = [1, 3, 4, 4, 5]
        self.assertEqual(peak_window(raw, fields, 5), dict(value=5, previous_change=2,
                         recorded=4, start_update=0, end_update=3))
        with self.assertRaises(ValueError):
            peak_window(raw[:216]+frame(4, 6, 5, 2, 0)+raw[288:], fields, 5)

    def test_control_determines_opening(self):
        self.assertEqual(sound_mode([dict(clip=422, update=30)]), "unused")
        late = dict(clip=611, update=600)
        self.assertEqual(sound_mode([late]), "later")
        self.assertEqual(sound_mode([late, dict(clip=611, update=599)]), "opening")

    def test_missing_count_alone_cannot_qualify(self):
        a, b = (dict(clip=611, occurrence=i) for i in (1, 2))
        before = [dict(a, delay=2), dict(b, delay=None)]
        after = [dict(a, delay=None), dict(b, delay=0)]
        self.assertEqual(starts(before, after), dict(lost=[(611, 1)], restored=[(611, 2)]))

    def test_keep_terminal_returns_only(self):
        def row(field, step, flag):
            return f"{field}\t{step}\tload\t{flag}".encode() + b"\t0"*16 + b"\n"
        pair = row(90, 4000, 0) + row(91, 4000, 1)
        self.assertEqual(program_window(pair + row(91, 4001, 0), 91), (pair, 1, 1))
        for bad in (row(91, 4000, 0), row(92, 4000, 1), row(90, 4001, 0),
                    row(91, 4001, 0) + pair):
            with self.assertRaises(ValueError):
                program_window(bad, 91)

    def test_program_spanning_two_holds(self):
        fields = [1, 3, 4, 5, 6, 7, 8, 100]
        holds = [(10, 40, {"repeat_program": 10}), (45, 85, {"repeat_program": 5})]
        drive = [(30, 50, "repeat_program", (110, 4)), (90, 95, "first_program", (114, 2))]
        table = {10: (58, 4), 14: (99, 2)}
        result = programs(drive, holds, fields, 100, table)
        self.assertEqual([e["held"] for e in result], [15, 0])
        self.assertEqual(result[0]["group"], 58)
        self.assertTrue(result[0]["repeat"])
        with self.assertRaises(ValueError):
            programs(drive, holds, fields, 100, {10: (58, 3), 14: (99, 2)})

    def test_longest_and_field_totals(self):
        fields = [1, 3, 3, 40, 71, 94]
        result = pressure(fields, [(3, 33, {"first_music": 30}),
                                   (40, 80, {"first_music": 8, "first_data": 32})])
        self.assertEqual(result["held"], 70)
        self.assertEqual(result["by_type"]["first_music"], 38)
        self.assertEqual([x["update"] for x in result["longest"]], [3, 2])
        with self.assertRaises(ValueError):
            pressure(fields, [(3, 33, {"first_music": 31})])


if __name__ == "__main__":
    unittest.main()
