import unittest
from point_switch import switches


def fixture():
    return [dict(field=10+i, mode=8, stage=3, team1=4, team2=5,
                 hp1=int(i == 0), hp2=int(i < 2),
                 point1=0xff3000 if i < 3 else 0xff3800,
                 point2=0xff3400 if i < 2 else 0xff3c00,
                 samples=737+i%2, gtick=i, vdp1=i//2, fatal=0, nofn=0, opx=0)
            for i in range(4)]


class PointSwitch(unittest.TestCase):
    def test_two_sides_and_earlier_entry(self):
        a = [12, 0x6035102, 0x028c, 0x3800, 1]+[0]*9
        p, q = switches(fixture(), [a, a])
        self.assertEqual((p["zero"], p["field"], p["pairs"], p["ticks"],
                          p["vdp1_changes"], p["first_entry"]), (11, 13, 1475, 2, 1, 12))
        self.assertEqual((q["side"], q["fields"], q["first_entry"]), (2, 0, None))

    def test_pre_zero_entry_is_separate(self):
        a = [10, 0x6035102, 0x028c, 0x3800, 1]+[0]*9
        b = [12, 0x6035102, 0x028c, 0x3c00, 257]+[0]*9
        p, q = switches(fixture(), [a, b, [13]+a[1:]])
        self.assertEqual((p["first_in_window"], p["first_entry"]), (10, 13))
        self.assertEqual((q["first_in_window"], q["first_entry"]), (12, 12))
        self.assertIsNone(switches(fixture(), [a])[0]["first_entry"])
        for record in (a, b):
            record[4] = 65535
            with self.assertRaises(ValueError):
                switches(fixture(), [record])
        rows = fixture()
        rows[0]["gtick"] = 9
        with self.assertRaises(ValueError):
            switches(rows, [])

    def test_censoring(self):
        self.assertEqual(switches(fixture()[:2], [])[0]["status"], "clipped")
        for key in ("team2", "stage", "mode", "point1", "hp1"):
            rows = fixture()
            rows[2][key] = 7
            self.assertNotIn("field", switches(rows, [])[0])

    def test_invalid_streams(self):
        for key in ("field", "samples", "opx", "gtick"):
            rows = fixture()
            rows[2][key] = 20
            with self.assertRaises(ValueError):
                switches(rows, [])
        for a in ([10], [11, 0x6035102, 0, 0x3800]+[0]*10, [15]*14):
            with self.assertRaises(ValueError):
                switches(fixture(), [a])
