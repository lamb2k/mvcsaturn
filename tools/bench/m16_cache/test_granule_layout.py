from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from granule_layout import SECTOR, plan, preflight, touched


class LayoutTest(TestCase):
    files = [(10, 30, "ROMG.BIN"), (30, 40, "MX80.BIN"), (40, 52, "MX81.BIN"),
             (52, 60, "NEXT.BIN"), (75, 80, "OTHER.BIN")]

    def test_space_and_order(self):
        result = plan(self.files[::-1], 102)
        self.assertEqual(result["table_sector"], 20)
        self.assertEqual(result["source"], (30, 52))
        self.assertEqual(result["destination"], (80, 102))
        self.assertEqual(result["starts"], {"MX80.BIN": 80, "MX81.BIN": 90})
        with self.assertRaises(ValueError):
            plan(self.files, 101)
        with self.assertRaises(ValueError):
            plan(self.files + [(49, 50, "X")], 102)
        with self.assertRaises(ValueError):
            plan(self.files, 102, sectors=23)

    def test_nonempty_destination(self):
        directory = [(a+150, b+150, n) for a, b, n in self.files]
        with patch("granule_layout.directory", return_value=directory):
            self.assertEqual(preflight(BytesIO(bytes(102*SECTOR))), plan(self.files, 102))
            with self.assertRaises(ValueError):
                preflight(BytesIO(bytes(102*SECTOR-1) + b"x"))

    def test_partial_overlaps_and_cut_commands(self):
        def line(start, count):
            return f"0 0 0 seek 0 {start+150} {count} 0 0 0 0 0 0 0 0 cut 0"
        lines = [line(27, 3), line(28, 3), line(51, 1), line(52, 28), line(79, 2)]
        self.assertEqual(touched(lines, plan(self.files, 102)), 3)
        with self.assertRaises(ValueError):
            touched([], plan(self.files, 102))
