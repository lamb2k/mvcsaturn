import unittest

from action_stage import BASES, copies, digest, setup


class PaidSetup(unittest.TestCase):
    def setUp(self):
        self.blob = bytes(17*2048)
        self.rows = [[b"boot", 11, 0, 0, BASES[2]+24000, BASES[3]+26208+13696],
                     [b"ready", 18, 0]]
        self.intervals = []
        self.loader = []
        pos = 8196
        for i, n in enumerate((4, 5, 5, 7)):
            self.intervals.append((11+2*i, 12+2*i, "first_data", (100+pos, n)))
            self.loader.append([12+2*i, b"S", b"read", b"ROMD.BIN", pos, n,
                                n*2048, b"same", hex(digest(bytes(n*2048)))])
            pos += n
        self.check = dict(first_conflict={3: (20, 18)}, triggers=[5])
        self.calls = [[b"arm", 105, 6], [b"begin", 105, 6, 0, 3996],
                      [b"end", 106, 6, 0, 3996], [b"expire", 120, 21, 18, 3]]

    def run_setup(self):
        return setup(self.rows, self.loader, self.intervals, 100, self.blob, 0, 19)

    def audit_calls(self, lifetime=False):
        return copies(self.calls, range(100, 140), self.check, self.intervals, 100, lifetime)

    def test_charge_three_transfers(self):
        self.assertEqual(self.run_setup(), dict(start=11, ready=18,
                         fragment_fields=[1, 1, 1], after_original=6))

    def test_changed_payload(self):
        self.loader[-1][8] = "0"
        with self.assertRaisesRegex(ValueError, "Changed preload"):
            self.run_setup()

    def test_wrong_destination(self):
        self.rows[0][5] += 4
        with self.assertRaisesRegex(ValueError, "location"):
            self.run_setup()

    def test_wrong_drive_extent(self):
        self.intervals[2] = (15, 16, "first_data", (8300, 5))
        with self.assertRaisesRegex(ValueError, "drive extent"):
            self.run_setup()

    def test_copy_before_expiry(self):
        self.assertEqual(self.audit_calls(), (5, 20, [(105, 106, 6, 3996)]))

    def test_missing_expiry(self):
        self.calls.pop()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.audit_calls()

    def test_reuse_after_expiry(self):
        self.calls.append([b"begin", 121, 22, 0, 3996])
        with self.assertRaisesRegex(ValueError, "expired"):
            self.audit_calls(True)

    def test_reuse_outside_action(self):
        self.calls[1][1:3] = [117, 18]
        self.calls[2][1:3] = [118, 18]
        with self.assertRaisesRegex(ValueError, "window"):
            self.audit_calls()
        self.assertEqual(self.audit_calls(True)[2], [(117, 118, 18, 3996)])

    def test_simultaneous_disc_copy(self):
        self.intervals.append((105, 108, "first_data", (4096, 4)))
        with self.assertRaisesRegex(ValueError, "Also read"):
            self.audit_calls()

    def test_unused(self):
        self.calls = []
        self.check = dict(first_conflict={}, triggers=[])
        self.assertEqual(self.audit_calls(), (None, None, []))


if __name__ == "__main__":
    unittest.main()
