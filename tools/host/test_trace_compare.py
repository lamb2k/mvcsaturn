"""Synthetic cases matching host_kernel.c, wtap.lua and the service bus logs."""
from pathlib import Path
import tempfile
import unittest

import observer_diff
import wcmp


class TraceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = Path(tmp.name) / "a"
        self.b = Path(tmp.name) / "b"
        self.host = "I 7\nP 10\nW 10 ff3000 4 11223344\nI 8\nW 14 ff3001 1 12\n"
        self.arcade = "I 7\nW 10 ff3002 3344 ffff\nW 10 ff3000 1122 ffff\nI 8\nW 14 ff3000 12 ff\nI 9\n"

    def check(self, left, right, **kwargs):
        self.a.write_text(left)
        self.b.write_text(right)
        return wcmp.compare(self.a, self.b, 7, 8, **kwargs)

    def test_endianness_and_halves(self):
        self.assertEqual(self.check(self.host, self.arcade), 5)
        self.assertEqual(self.check(self.host.replace("3001", "3000"),
                                    self.arcade.replace("12 ff\n", "1200 ff00\n")), 5)

    def test_short_prefix_or_missing_marker(self):
        for bad in ("", self.arcade[:-4], self.arcade.replace("I 8\n", ""),
                    self.arcade.replace("I 8", "I 7"), self.arcade.replace("I 7", "I 6"),
                    self.arcade.replace("W 14 ff3000 12 ff\n", "")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check(self.host, bad)

    def test_bad_write_and_call_site(self):
        for bad in ("W 13 ff3000 12 ff", "W 14 ff3000 13 ff", "W 14 ff3000 12 1",
                    "W 14 ff3000", "X 14 ff3000 12 ff"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check(self.host, self.arcade.replace("W 14 ff3000 12 ff", bad))

    def test_repeated_pc_order(self):
        with self.assertRaisesRegex(ValueError, "IRQ 7"):
            self.check(self.host.replace("4 11223344", "2 1122\nW 10 ff3002 2 3344"), self.arcade)

    def test_mask_is_opt_in(self):
        extra = self.host.replace("P 10", "W 10 ff2300 2 ffff")
        with self.assertRaises(ValueError):
            self.check(extra, self.arcade)
        self.assertEqual(self.check(extra, self.arcade, legacy=True), 5)

    def test_cap_and_vacuous(self):
        with self.assertRaisesRegex(ValueError, "WTR_MAX"):
            self.check(self.host, self.arcade, limit=2)
        with self.assertRaisesRegex(ValueError, "no comparable"):
            self.check("I 7\nI 8\n", "I 7\nI 8\nI 9\n")

    def test_observer(self):
        for path in (self.a, self.b):
            path.mkdir()
            (path / "frames.tsv").write_text("1 0 0 0 0 0 0 0 0\n")
            (path / "stores.tsv").write_text("1 10 20 ab ffff\n")
            (path / "bus.tsv").write_text("1 1 10 20 ab ffff\n1 2 16 20 ab ffff\n")
        self.assertIn("bus=2/2", observer_diff.compare(self.a, self.b, 1))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            observer_diff.compare(self.a, self.b, 2)
        with self.assertRaisesRegex(ValueError, "shared"):
            observer_diff.compare(self.a, self.a, 1)
        with (self.b / "bus.tsv").open("a") as fp:
            fp.write("1 2 16 20 ab ffff\n")
        with self.assertRaisesRegex(ValueError, "bus=2/3"):
            observer_diff.compare(self.a, self.b, 1)
        (self.b / "stores.tsv").write_text("1 10 20 ac ffff\n")
        with self.assertRaisesRegex(ValueError, "store log"):
            observer_diff.compare(self.a, self.b, 1)
