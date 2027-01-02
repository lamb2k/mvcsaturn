import unittest

from match_batches import COMMON, FIGHTER, service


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
