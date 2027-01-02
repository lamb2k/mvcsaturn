import unittest

from park_check import audit, music


class ParkCheck(unittest.TestCase):
    log = (b"10 1 init 1\n10 1 defer 4000 -1\n22 4 ask 4000 0\n23 4 copy 4000\n"
           b"25 5 ask 5000 -1\n45 6 ask 4000 0\n45 6 copy 4000\n")
    disk = [(18, 4000), (38, 5000)]

    def test_repeat_and_opening(self):
        self.assertEqual(audit(self.log, [4000], self.disk, 20),
                         [(22, 23, 4000), (45, 45, 4000)])

    def test_reject_bad_events(self):
        for bad in (self.log.replace(b"defer", b"ask"), self.log.replace(b"4000 0", b"4000 1"),
                    self.log.replace(b"23 4 copy", b"28 4 copy"),
                    self.log.replace(b"copy 4000", b"copy 4100"), self.log.rsplit(b"45 6 copy", 1)[0]):
            with self.assertRaises(ValueError):
                audit(bad, [4000], self.disk, 20)

    def test_reject_missing_or_extra_disc_transfer(self):
        for disk in (self.disk[1:], self.disk * 2, [(18, 4000), (50, 5000)]):
            with self.assertRaises(ValueError):
                audit(self.log, [4000], disk, 20)

    def test_key_on(self):
        prefix = b"field s21\n1 4\n10 0\n"
        self.assertEqual(music(lambda _: prefix + b"12 1\n", 10), 12)
        for tail in (b"", b"12 2\n"):
            with self.assertRaises(ValueError):
                music(lambda _: prefix + tail, 10)


if __name__ == "__main__":
    unittest.main()
