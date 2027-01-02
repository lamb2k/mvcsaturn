import unittest

from match_sound import PARTS, RING, transfer


class SoundTest(unittest.TestCase):
    def setUp(self):
        self.fields = [1]+list(range(51, 4051))
        self.log = ["10 0 8 seek 37877 13786 31 49 0 49 0 0 0 0 40 cut x".split(),
                    "40 0 8 seek 13808 53142 4 30 0 30 0 0 0 0 52 done x".split()]
        loader = []
        for i, (sector, n, checksum) in enumerate(PARTS):
            start = 10+10*i
            loader.append(f"{start+9} S read SND06.BIN {sector} {n} {n*2048} same ".encode()+checksum)
        slots = " ".join(f"{i}:{k}:{a}:{n}" for i, (k, a, n) in enumerate(RING))
        voices = []
        for f in range(41, 4051):
            voices.append(f"C {f} 1 207872 216016 39714 " + "0 "*10 + slots)
            if f in (81, 98, 510, 700):
                k, a = {81: (422, 212188), 98: (481, 207872),
                        510: (611, 217176), 700: (623, 423888)}[f]
                for tag in ("Q", "K"):
                    voices.append(f"{tag} {f} 1 4 {k} 5 4 5 {a}")
        self.trace = {
            "opening215.tsv": b"10 40 1 39714 216016 207872 212188 217176 222540 234092 423888",
            "ldchk.tsv": b"\n".join(loader),
            "voices.tsv": "\n".join(voices).encode(),
        }

    def check(self, mode="opening"):
        return transfer(self.trace.__getitem__, self.log, 10, self.fields, mode)

    def test_full_trace(self):
        self.assertEqual(self.check()["protected_snapshots"], 4010)
        self.assertEqual(self.check()["first_slot_change"], {})
        for wrong in ("unused", "later"):
            with self.assertRaises(ValueError):
                self.check(wrong)

    def test_displacement(self):
        rows = self.trace["voices.tsv"].splitlines()
        rows[1] = rows[1].replace(b"3:301:222540:11552", b"3:300:222540:11552")
        self.trace["voices.tsv"] = b"\n".join(rows)
        self.assertEqual(self.check()["first_slot_change"], {301: 42})

    def test_reject_damage(self):
        for name, old, new in [
            ("opening215.tsv", b"423888", b"423890"),
            ("ldchk.tsv", PARTS[1][2], b"bad"),
            ("voices.tsv", b"Q 700 1 4 623 5 4 5 423888", b"Q 700 1 4 623 5 4 5 0"),
            ("voices.tsv", b"C 400 1 207872 216016", b"C 400 1 207872 218112"),
            ("voices.tsv", b"C 42 1", b"C 43 1"),
            ("voices.tsv", b"0:481:207872", b"0:481:423887"),
        ]:
            original = self.trace[name]
            self.trace[name] = original.replace(old, new, 1)
            with self.assertRaises(ValueError):
                self.check()
            self.trace[name] = original
        self.log[1][4] = "13798"
        with self.assertRaises(ValueError):
            self.check()
