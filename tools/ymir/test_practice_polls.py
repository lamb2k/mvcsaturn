from dataclasses import replace
import unittest

from practice_delivery import Sample
from practice_polls import check_polls, matched_selection


def window(home):
    tick, write, enqueue, irq = ((0x601dafa, 0x601dbca, 0x6018fde, 0x60190b0)
                                 if home else (0x601daf6, 0x601db4c, 0x6019054, 0x60190ac))
    fields = {i: dict(iq=0, iq_h=5 if i < 3 else 7, raw=0xffffffff,
                      poll1=9 if i < 3 else 11, poll2=9 if i < 3 else 11,
                      pad1=0xffb8, pad2=0xfff8) for i in (1, 2, 3)}
    fields[3]['raw'] = 0xffffffbf
    events = []
    for k, raw in enumerate((0xffffffff, 0xffffffbf)):
        def event(pc, op, regs, n=0, offset=0):
            events.append([3, pc, op, 0, 2023+k, 5+k+offset, n, raw, raw, raw, *regs])

        event(tick, 0xd13e if home else 0x6422, [16, 0, 0, 0, 0])
        for i, (address, byte) in enumerate(((1, 0), (3, 10), (5, 240), (99, 1), (31, 16))):
            event(write+6*i, 0x2120 if home else 0x2130,
                  [0, 0x20100000+address, byte if home else 0, 0 if home else byte, 0])
        event(enqueue, 0x2a12 if home else 0x2812, [4+4*k, 1, 0x60dfc50, raw, 0])
        event(irq, 0x2f86, [0]*5, 1)
        event(0x601d9d4, 0x2f86, [0, 0, 0, 0, raw], offset=1)
    return events, fields


class PollTest(unittest.TestCase):
    def test_selection_uses_game_count_including_neutral(self):
        first = Sample(10, 2024, 3916, 3916, 0xffffffbf, (16, 0))
        end = Sample(11, 2025, 3916, 3916, 0xffffffff, (0, 0))
        ref = [first, end]
        trial = [replace(s, delivery_field=3921, decoded_field=3921) for s in ref]
        self.assertEqual(matched_selection(ref, trial, 2024, 2025), 2)
        for bad in ([], ref[:1], ref[::-1], ref*2, [first, first],
                    [first, replace(end, head=12)], [first, replace(end, raw=first.raw)],
                    [first, replace(end, held=first.held)]):
            with self.assertRaises(ValueError):
                matched_selection(ref, bad, 2024, 2025)
        with self.assertRaises(ValueError):
            matched_selection(ref, trial, 2025, 2024)

    def test_previous_request_and_two_calls_in_one_field(self):
        for home in (False, True):
            a, b = check_polls(*window(home), home=home)
            self.assertIsNone(a.source_field)
            self.assertEqual((a.raw, b.raw), (0xffffffff, 0xffffffbf))
            self.assertEqual((b.number, b.field, b.source_field, b.counter), (11, 3, 3, 2024))

    def test_reject_wrong_slot_instruction_data_or_callback(self):
        for home in (False, True):
            for i, j in ((0, 10), (1, 11), (2, 2), (5, 3), (6, 10), (6, 12),
                         (6, 13), (7, 8), (8, 14), (15, 7), (16, 4), (17, 6)):
                events, fields = window(home)
                events[i][j] ^= 1
                with self.assertRaises(ValueError):
                    check_polls(events, fields, home=home)
            events, fields = window(home)
            for i in range(len(events)):
                with self.assertRaises(ValueError):
                    check_polls(events[:i]+events[i+1:], fields, home=home)
            fields[2]['poll2'] += 1
            with self.assertRaises(ValueError):
                check_polls(events, fields, home=home)
