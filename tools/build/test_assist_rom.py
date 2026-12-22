import unittest
from pathlib import Path
from unittest.mock import patch

from assist_rom import exclusive, read_trace, verified_keys


def trace(p1=32, p2=4, frame=2805, extra=""):
    return (f"start 1234 1 {p1} {p2} 45 12\n"
            f"0001 {frame}\n{extra}end 5678 8 {1 + extra.count(chr(10))}\n")


class AssistROMTest(unittest.TestCase):
    def test_each_side(self):
        for side, picks in (("a", (32, 4)), ("b", (4, 32))):
            with patch.object(Path, "read_text", side_effect=[
                    trace(*picks, extra="0400 2810\n"), trace(*picks)]):
                self.assertEqual(exclusive(Path("."), side), {0x400})

    def test_reject_mismatches(self):
        for control in (trace(frame=2806), trace(p2=8), trace().replace("1234", "4321")):
            with patch.object(Path, "read_text", side_effect=[trace(), control]):
                with self.assertRaises(ValueError):
                    exclusive(Path("."), "a")
        for text in ("", trace(extra="0001 2820\n"), trace(extra="10000 2820\n"),
                     trace(frame=3400), trace().replace("end 5678 8", "end 5678 4")):
            with patch.object(Path, "read_text", return_value=text):
                with self.assertRaises(ValueError):
                    read_trace(Path("input"))

    def test_wrong_map_rejected_before_traces(self):
        with self.assertRaisesRegex(ValueError, "resident map"):
            verified_keys(".", bytes(524288), bytes(4194304))


if __name__ == "__main__":
    unittest.main()
