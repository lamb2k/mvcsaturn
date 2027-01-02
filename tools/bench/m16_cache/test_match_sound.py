import unittest

from match_sound import PAIR_PARTS, PAIR_RING, PARTS, RING, missed_starts, transfer


class MissedStartTest(unittest.TestCase):
    def test_retired_slot_and_matching_span(self):
        data = {
            "voices.tsv": (b"C 9 0 " + b"0 "*13 + b"2:7:600:8\n"
                           b"C 10 0 " + b"0 "*13 + b"2:8:620:8\n"
                           b"Q 10 2 100 7 30 1 30 0\nQ 14 3 100 7 30 1 34 0\n"
                           b"Q 17 4 100 7 31 1 36 620\n"),
            "ldchk.tsv": (b"11 S read SND06.BIN 1 1 2048 same abc\n"
                          b"14 S read SND06.BIN 1 2 3000 same abc\n"
                          b"15 S read SND06.BIN 1 2 4096 same abc\n")}
        events = [dict(clip=7, occurrence=1, delay=None, update=1, checked_at=10, born=1)]
        def report(end):
            return missed_starts(data.__getitem__, events, {7: (3, 4094, 8, 0)}, end)[0]
        self.assertIsNone(report(15)["next_matching_response"])
        self.assertEqual(report(20)["fields_after_check"], 1)
        self.assertEqual(report(20)["previous_slot_loss"], dict(field=10, slot=2, replacement=8))
        self.assertEqual(report(20)["last_delay"], 4)
        data["voices.tsv"] = data["voices.tsv"].replace(b"34 0", b"34 620")
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            report(20)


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

    def test_pinned_pair_and_split_transfer(self):
        def entries(ring):
            return " ".join(f"{i}:{k}:{a}:{n}" for i, (k, a, n) in enumerate(ring)).encode()
        self.trace["opening215.tsv"] = b"10 40 1 34350 208448 207872 212188 418524 217176 228728 423888 416320"
        for old, new in zip(PARTS, PAIR_PARTS):
            self.trace["ldchk.tsv"] = self.trace["ldchk.tsv"].replace(old[2], new[2])
        voices = self.trace["voices.tsv"].replace(entries(RING), entries(PAIR_RING))
        voices = voices.replace(b"216016 39714", b"208448 34350").replace(b" 5 217176\n", b" 5 418524\n")
        self.trace["voices.tsv"] = voices+b"\nQ 4050 1 4 612 5 4 5 416320"
        def check_pair():
            return transfer(self.trace.__getitem__, self.log, 10, self.fields, "opening", pin_pair=True)
        self.assertEqual(check_pair()["protected_snapshots"], 4010)
        with self.assertRaises(ValueError):
            self.check()
        self.trace["voices.tsv"] = self.trace["voices.tsv"][:-6]+b"0"
        with self.assertRaisesRegex(ValueError, "Pinned sound"):
            check_pair()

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
