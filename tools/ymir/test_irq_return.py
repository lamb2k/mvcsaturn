import unittest

from irq_return import ACCEPT, ENTRY, INSTRUCTION, RETURN, RTE, Event, classify, parse


def example(reenter):
    rte = Event(1, 7713, 230, INSTRUCTION, 30, RTE, 43, 0, 0, 1000, 240, 7, 0, 0)
    ret = rte._replace(seq=2, kind=RETURN, pc=400, a=1008)
    slot = rte._replace(seq=3, serial=31, pc=RTE+2, a=9, b=1, c=8, sp=1008, sr=1)
    resume = slot._replace(seq=4, serial=32, pc=400, a=9, b=0, c=7)
    accept = resume._replace(serial=31, kind=ACCEPT, a=64, b=15, c=13)
    entry = rte._replace(seq=5, serial=32, pc=ENTRY, a=0x2fe6, c=3, sr=0xf1)
    return [rte, ret, slot] + ([accept, entry] if reenter else [resume])


def lines(rows):
    return [" ".join(map(str, r)) for r in rows]


class ReturnTests(unittest.TestCase):
    def test_same_line(self):
        for mode, result in [(False, "resumed"), (True, "reentered")]:
            self.assertEqual(classify(parse(lines(example(mode))), 0), result)

    def test_required_events(self):
        for mode in (True, False):
            rows = example(mode)
            for i in range(len(rows)):
                with self.assertRaises(ValueError):
                    classify(rows[:i] + rows[i+1:], 0)

    def test_changed_frame_vector_and_serial(self):
        for i, fields in [(0, dict(b=1)), (1, dict(a=1012)), (2, dict(b=0)),
                          (2, dict(a=8)), (3, dict(pc=402)), (3, dict(serial=32)),
                          (3, dict(a=65)), (3, dict(c=12)), (4, dict(serial=33)),
                          (4, dict(pc=ENTRY+2)), (4, dict(sp=1012)), (4, dict(sr=0xf0))]:
            rows = example(True)
            rows[i] = rows[i]._replace(**fields)
            with self.subTest(i=i, fields=fields), self.assertRaises(ValueError):
                classify(rows, 0)

    def test_truncated_or_reordered(self):
        rows = example(False)
        for change in [dict(seq=3), dict(field=7708), dict(line=229), dict(serial=31)]:
            with self.assertRaises(ValueError):
                parse(lines(rows[:-1]+[rows[-1]._replace(**change)]))
        with self.assertRaises(ValueError):
            classify(rows[:-1]+[rows[-1]._replace(serial=33)], 0)
