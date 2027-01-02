import unittest

from match_batches import CARRY, COMMON, FIGHTER, service


class MatchBatchesTest(unittest.TestCase):
    def setUp(self):
        self.expected = []
        self.calls, self.rows = [], []
        for i, (pos, sectors) in enumerate(COMMON + FIGHTER):
            file = "SND00.BIN" if i < 3 else "SND18.BIN"
            self.expected.append((file.encode(), pos, sectors, b"abc"))
            self.calls.append(f"{10*i+1} {i} {int(i >= 3)} 2 {8 if i >= 3 else 2}")
            self.rows.append(f"{10*i+8} S read {file} {pos} {sectors} {sectors*2048} same abc")
        self.calls.append("61 6 2 2 2")
        self.rows.insert(3, "30 S read SND18.BIN 58 7 14336 same def")

    def run_service(self):
        return service("\n".join(self.calls).encode(), "\n".join(self.rows).encode(),
                       10, 70, self.expected)

    def test_complete(self):
        self.assertEqual(self.run_service(), dict(begin=31, delivered=[8, 18, 28, 38, 48, 58],
                                                  acknowledged=61))

    def test_early_prefix_in_carry_trial_only(self):
        calls = [b"1 0 0 2 2", b"3 0 0 2 2", b"5 0 0 2 2", b"7 0 1 2 2",
                 b"9 1 1 2 8", b"11 1 1 2 8", b"13 1 1 2 8", b"15 1 2 2 2"]
        rows, expected = [], []
        for i, (start, count) in enumerate(COMMON+CARRY):
            name = "SND00.BIN" if i < 3 else "SND18.BIN"
            expected.append((name.encode(), start, count, b"abc"))
            rows.append(f"{2*i+2} S read {name} {start} {count} {count*2048} same abc")

        def check(carry):
            return service(b"\n".join(calls), "\n".join(rows).encode(), 7, 16, expected, carry=carry)
        self.assertEqual(check(True)["delivered"], [2, 4, 6, 8, 10, 12, 14])
        with self.assertRaises(ValueError):
            check(False)
        calls[3] = b"7 0 1 2 8"
        with self.assertRaises(ValueError):
            check(True)

    def test_eight_at_update_zero_requires_explicit_carry_variant(self):
        calls = [f"{i*10+1} {int(i >= 4)} " + line.split(" ", 2)[2]
                 for i, line in enumerate(self.calls)]

        def check(carry=True, early_eight=True):
            return service("\n".join(calls).encode(), "\n".join(self.rows).encode(),
                           31, 70, self.expected, carry=carry, early_eight=early_eight)

        self.assertEqual(check()["delivered"], [8, 18, 28, 38, 48, 58])
        with self.assertRaises(ValueError):
            check(carry=False)
        with self.assertRaises(ValueError):
            check(early_eight=False)
        for i, wrong in [(3, "31 0 1 2 2"), (4, "41 0 1 2 8"), (3, "32 0 1 2 8")]:
            saved, calls[i] = calls[i], wrong
            with self.assertRaises(ValueError):
                check()
            calls[i] = saved

    def test_rejects(self):
        for rows, i, old, new in [
            (self.calls, 1, "2 2", "2 8"),
            (self.calls, 3, "2 8", "2 2"),
            (self.calls, 4, "41", "31"),
            (self.calls, 6, "61", "71"),
            (self.rows, 4, "same", "wrong"),
            (self.rows, 3, "58", "18"),
            (self.rows, 5, "abc", "ab"),
            (self.rows, 6, "58", "47"),
            (self.rows, 6, "14336", "14335"),
        ]:
            saved = rows[i]
            rows[i] = saved.replace(old, new)
            with self.subTest(row=rows[i]), self.assertRaises(ValueError):
                self.run_service()
            rows[i] = saved
        self.calls.pop()
        with self.assertRaises(ValueError):
            self.run_service()
