import unittest

from publication_clock import measure


def sample(field, tick, live):
    row = [0] * 65
    row[0] = row[11] = field
    row[1] = row[59] = (65535 + field) % 65536
    row[16] = 1474 if field % 2 else 1476
    row[24] = tick
    row[58] = (live % 256) << 8
    row[60] = tick % 128
    row[61] = tick % 256
    return row


class PublicationClock(unittest.TestCase):
    def test_wrap_delay_then_catchup(self):
        rows = [sample(0, 255, 255), sample(1, 255, 256), sample(2, 256, 256)]
        result = measure(rows, first=0, last=2, windows=iter([1, 2, 3]))
        self.assertEqual(result["pairs"], 1475)
        self.assertEqual(result["windows"], {1: 1, 2: 0})
        self.assertEqual(result["offsets"], {0: 2, 1: 1})
        self.assertEqual(result["live_hz"], 44100 / 1475)
        self.assertEqual(result["published"], 1)

    def test_initial_lead_is_not_an_update(self):
        r = measure([sample(3, 127, 128), sample(4, 128, 128)], first=3, last=4)
        self.assertEqual((r["published"], r["live"]), (1, 0))

    def test_incomplete_or_invalid(self):
        for rows in ([], [sample(0, 0, 0)], [sample(0, 0, 0), sample(2, 1, 1)],
                     [sample(0, 0, 0), sample(1, 1, 0)],
                     [sample(0, 0, 0), sample(1, 9, 9)],
                     [sample(0, 0, 0), sample(1, 128, 0)]):
            with self.assertRaises(ValueError):
                measure(rows, first=0, last=1)
        for index, value in ((11, 0), (16, 1475), (59, 1), (60, 0), (61, 0),
                             (33, -1), (63, 2**32), (24, True)):
            row = sample(1, 1, 1)
            row[index] = value
            with self.subTest(index=index), self.assertRaises(ValueError):
                measure([sample(0, 0, 0), row], first=0, last=1)
