import unittest

from practice_clock import timeline, timer_offsets


def fixture():
    return [
        (10, 0xd12, 0x4020, 0xff00, 0xff00),
        (10, 0x6d2, 0x448a, 0xffff, 0xffff),
        (10, 0xab7c, 0x4488, 0xffff, 0xffff),
        (10, 0x12bf2, 0x4008, 0x53, 0xff),
        (10, 0xab7c, 0x4488, 0, 0xffff),
        (10, 0x12bf2, 0x4008, 0x52, 0xff),
        (11, 0xd12, 0x4020, 0xff00, 0xff00),
        (11, 0x6d2, 0x448a, 0, 0xffff),
    ]


def parse(rows):
    return timeline(rows, 10, 2, 65534, 65534)


class TestPracticeClock(unittest.TestCase):
    def test_control_boundary_is_visible(self):
        rows = fixture()
        a = parse(rows)
        b = parse(rows[:5] + rows[6:] + [(11, *rows[5][1:])])
        self.assertEqual(a.update_polls, (1, 1))
        self.assertEqual(timer_offsets(a, a), [])
        self.assertEqual(timer_offsets(a, b), [(1, 1, 2)])

    def test_reject_changes(self):
        rows = fixture()
        a = parse(rows)
        for i in range(len(rows)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                timer_offsets(a, parse(rows[:i] + rows[i+1:]))
        for i in (2, 3, 4, 5):
            copy = rows.copy()
            f, pc, addr, value, mask = copy[i]
            copy[i] = (f, pc, addr, value ^ 1, mask)
            with self.subTest(i=i), self.assertRaises(ValueError):
                timer_offsets(a, parse(copy))
        with self.assertRaises(ValueError):
            timer_offsets(a, parse(rows[:4] + [rows[5], rows[4]] + rows[6:]))

    def test_entry_phase(self):
        a = parse(fixture())
        self.assertEqual(a, parse([(10, 0x342, 0x4488, 65534, 65535)] + fixture()))
        odd = fixture()
        odd[2] = (10, 0xab7c, 0x4488, 0, 65535)
        odd[4] = (10, 0xab7c, 0x4488, 1, 65535)
        with self.assertRaises(ValueError):
            timer_offsets(a, timeline(odd, 10, 2, 65535, 65534))
