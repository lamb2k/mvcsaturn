"""Synthetic field boundaries, drive history and retained recording formats."""
import io
import unittest

from compare import STEP
from drive_overlap import commands, data_read_fields, directory, overlap, report, shared_reads

FILES = [(200, 210, "ROMD.BIN"), (220, 250, "OVL.BIN")]


def row(start, end, fad=200, length=4, state="done"):
    return f"{start} 0 8 seek 0 {fad} {length} 30 2 8 15 3 5 0 {end} {state} 60052c4"


class TestDriveOverlap(unittest.TestCase):
    def test_data_read_fields(self):
        rows = [row(1, 10), row(10, 10), row(11, 23, 204), row(23, 35, 204),
                row(36, 37, state="cut"), row(37, 38, 220), row(38, 39, length=3),
                row(39, 40)]
        self.assertEqual(data_read_fields(commands(rows, FILES, 0), 10, 40), {0: 1, 12: 2})

    def test_history_and_boundaries(self):
        rows = [row(1, 10), row(99, 107), row(107, 122, 220, state="cut"),
                row(125, 145, 220), row(150, 155, 200, 3)]
        spans = list(commands(rows, FILES, 40))
        self.assertEqual(spans[-1][2], "first_data")
        self.assertEqual(overlap([100, 130, 159], spans), [
            (100, 130, dict(repeat_data=7, cut_program=15, first_program=5, outside_commands=3))
        ])
        self.assertEqual(overlap([100, 129], spans), [])

    def test_invalid(self):
        for rows in ([row(1, 20), row(19, 22)], [row(1, 3, 208)], [row(3, 2)],
                     [row(1, 10, length=0)], ["1 2"], [row(1, 2, state="unknown")]):
            with self.assertRaises(ValueError):
                list(commands(rows, FILES, 0))
        with self.assertRaises(ValueError):
            directory(io.BytesIO(b""))

    def test_retained_update_history(self):
        # A retained recording may have no picture stream. Never silently substitute updates.
        rows = [" ".join(STEP)]
        for i in range(3001):
            field = 100 + i + (29 if i > 12 else 0)
            rows.append(f"{i} {field}" + " 0" * (len(STEP) - 2))
        data = {"step.tsv": "\n".join(rows).encode()}
        history = {}
        result = report(data.__getitem__, [row(112, 142)], FILES, 3000, updates=True,
                        history=history)
        self.assertEqual(history, {(200, 4): 30})
        self.assertEqual(shared_reads([history, {(200, 4): 13, (200, 3): 5}]), [
            dict(minimum=2, commands=1, transfer_kib=8, fields=43),
            dict(minimum=1, commands=2, transfer_kib=14, fields=48)])
        self.assertEqual(result["metric"], "update")
        self.assertEqual(result["intervals_30"], 1)
        self.assertEqual(result["peak"]["update"], 12)
        self.assertEqual(result["peak"]["overlap"]["first_data"], 30)
        with self.assertRaises(KeyError):
            report(data.__getitem__, [row(112, 142)], FILES, 3000)


if __name__ == "__main__":
    unittest.main()
