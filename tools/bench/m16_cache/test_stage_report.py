import unittest

from stage_report import check_stage


class StageTest(unittest.TestCase):
    log = (b"10 0 begin 900\n72 0 staged 900\n72 0 held 128 0 0\n"
           b"240 1 held 128 72 0\n720 350 held 128 4 2\n")
    drive = b"10 0 8 seek 2714 55542 128 154 0 0 0 154 154 0 72 done 60052c4\n"

    def test_stage_before_opening(self):
        self.assertEqual(check_stage(self.log, self.drive, 238), (62, [720]))

    def test_rejects_incomplete_or_late(self):
        for drive in [self.drive * 2, self.drive.replace(b"done", b"cut"),
                      self.drive.replace(b" 128 ", b" 64 "), self.drive.replace(b"72 done", b"73 done")]:
            with self.subTest(drive=drive), self.assertRaises(ValueError):
                check_stage(self.log, drive, 238)
        with self.assertRaises(ValueError):
            check_stage(self.log, self.drive, 72)

    def test_rejects_invalid_ownership(self):
        for log in [self.log.replace(b"72 0\n", b"72 1\n"),
                    self.log.replace(b"held 128", b"held 127"),
                    self.log.replace(b"240 1", b"240 0"),
                    self.log.replace(b"staged 900", b"staged 800")]:
            with self.subTest(log=log), self.assertRaises(ValueError):
                check_stage(log, self.drive, 238)
