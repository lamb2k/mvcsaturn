import struct
import unittest

from burst_retention import admissions, closed_programs, holds
from opening_programs import Request


class BurstRetention(unittest.TestCase):
    def test_drop_only_the_observation_tail(self):
        early = b"100\t4000\tgroup\t1\t2" + b"\t0"*15 + b"\n"
        call = b"120\t4001\tgroup\t0\t2" + b"\t0"*15 + b"\n"
        lookup = call.replace(b"group", b"load")
        self.assertEqual(closed_programs(early+call+lookup, 120), (early, 2))
        for extra in (call+early, call.replace(b"120", b"119"),
                      call.replace(b"4001", b"4000")):
            with self.assertRaises(ValueError):
                closed_programs(early+extra, 120)

    def test_charge_by_onset(self):
        def visible(tail):
            raw = b"".join(struct.pack("<18I", i, min(i, 3980) + int(i >= tail)
                                       + int(i >= 4080), *([0]*16)) for i in range(1, 4102))
            return raw.replace(b"\n", b"\r\n")
        fields = list(range(1, 4102))
        report = holds(visible(4025), fields, 3992)
        self.assertEqual(report, dict(count=1, fields=45, peak=45, crossing=[(3980, 4025)],
                                      focus=[(3979, 3980, 4025, 45)]))
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            holds(self.frozen(), fields, 3992)

    @staticmethod
    def frozen():
        raw = b"".join(struct.pack("<18I", i, min(i, 3980), *([0]*16))
                       for i in range(1, 4102))
        return raw.replace(b"\n", b"\r\n")

    def test_first_read_and_survival(self):
        def event(step, source, page):
            return Request(10*step, 10*step+9, step, 40, 0, source,
                           (page, 3, 0x2400000+(211+page)*4096) if page else ())
        first = event(1, "disc", 640)
        next_read = event(3993, "resident", 640)
        marker = f"15 1 40 {0x28e550} 0".encode()
        def check(events, records=marker):
            return admissions(events, records, [40], {419: (40, 5)})[40]
        self.assertEqual(check([first, next_read])["later"], [(3992, "resident", True)])
        self.assertEqual(check([first, event(20, "disc", 0)])["later"], [(19, "disc", False)])
        for events, records in (([first], marker+b"\n"+marker), ([first], b""),
                                ([next_read], marker), ([event(1, "disc", 690)], marker),
                                ([first], marker.replace(b"15 ", b"20 "))):
            with self.assertRaises(ValueError):
                check(events, records)
