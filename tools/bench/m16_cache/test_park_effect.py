import unittest

from park_effect import audit


class EffectTest(unittest.TestCase):
    read = b"32 10 read 1 2 350 0 2 1\n"
    copy = b"33 10 copy 1 2 350\n"
    disk = b"45 S read SND12.BIN 1 2 4096 same\n"

    def test_matching(self):
        start = b"20 S read SND12.BIN 1 2 4096 same\n"
        events = self.read + self.copy + b"34 11 read 1 2 350 1 3 0\n"
        # A later partial request for this range still goes to disc.
        self.assertEqual(audit(events, start + self.disk, 25, 31, True),
                         dict(disc=1, clip_and_duration=[(350, 1)]))

    def test_control(self):
        read = self.read.replace(b"2 1\n", b"2 0\n")
        self.assertEqual(audit(read, self.disk, 25, 31, False)["disc"], 1)

    def test_rejects_incomplete_or_ambiguous(self):
        events = self.read + self.copy
        for bad, disk in [(self.read, b""), (events, self.disk),
                          (events.replace(b"copy 1", b"copy 2"), b""),
                          (events.replace(b"0 2 1", b"1 3 1"), b""),
                          (events.replace(b"32 10", b"30 10"), b""),
                          (events + self.copy, b"")]:
            with self.subTest(events=bad, disk=disk), self.assertRaises(ValueError):
                audit(bad, disk, 25, 31, True)
