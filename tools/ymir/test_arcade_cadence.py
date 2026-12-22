import unittest
from arcade_cadence import check


class ArcadeCadence(unittest.TestCase):
    def setUp(self):
        self.sat = [dict(gf=i, io=[0xfffe, 0xffff, 0xffff]) for i in range(3)]
        self.lines = []
        self.taps = []
        for i, tick in enumerate((126, 127, 0, 0)):
            self.lines.append(f"{i} {10+i} {tick} {153 if not i else 152}" + " 0"*41)
            if i == 1:
                self.taps.extend(["0 11 126 1 16728340 32512 65280", "1 11 127 1 16728340 32512 65280"])
            if i == 2:
                self.taps.extend(["1 12 127 1 16728340 0 65280", "2 12 0 1 16728340 0 65280"])
            for port, mask in [(32,65280),(32,255),(0,255),(16,255),
                               (0,65280),(16,255),(32,65280)]:
                self.taps.append(f"{i} {10+i} {tick} 0 {0x804000+port} {65535 if port else 65534} {mask}")

    def test_wrap_and_hold(self):
        result = check(self.lines, self.taps, self.sat)
        self.assertEqual(result["holds"], [13])
        self.assertEqual(result["reads"], 21)
        self.assertEqual(result["cadence"]["updates"], 1)

    def test_anchor(self):
        with self.assertRaisesRegex(ValueError, "unverified tick"):
            check(self.lines, self.taps[:7]+self.taps[8:], self.sat)
        with self.assertRaisesRegex(ValueError, "discontinuous timer"):
            check([self.lines[0].replace("0 10 ", "0 9 ")]+self.lines[1:], self.taps, self.sat)

    def test_late_capture(self):
        result = check(self.lines, self.taps, self.sat[1:], skip_after_anchor=1)
        self.assertEqual((result["first"], result["reads"], result["holds"]), (12, 14, [13]))
        for skip in (-1, True, 2):
            with self.assertRaises(ValueError):
                check(self.lines, self.taps, self.sat[1:], skip_after_anchor=skip)
        with self.assertRaisesRegex(ValueError, "skipped countdown"):
            check([v.replace("2 12 0", "3 12 0") for v in self.lines],
                  self.taps, self.sat[1:], skip_after_anchor=1)

    def test_reject(self):
        for rows in [self.taps[:-1], self.taps[:14]+self.taps[15:],
                     self.taps+["3 13 0 1 16728340 0 65280"],
                     [v.replace("65534 255", "65535 255") for v in self.taps],
                     [v.replace("3 13 0 0", "3 13 1 0") for v in self.taps]]:
            with self.assertRaises(ValueError):
                check(self.lines, rows, self.sat)
        with self.assertRaises(ValueError):
            check(self.lines[1:], self.taps, self.sat)
