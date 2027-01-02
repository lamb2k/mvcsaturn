import unittest

from stage_effects import FIRST, LENGTH, install, payload, transfer


class StageEffects(unittest.TestCase):
    def test_occupied_or_short_arena_is_rejected(self):
        sound = bytes(i % 251 for i in range(28000))
        cold = bytes(23*4096)
        code = b"demo"
        data = install(cold, code, sound)
        self.assertEqual(len(data), len(cold))
        self.assertEqual(data[:FIRST], cold[:FIRST])
        self.assertEqual(data[FIRST:FIRST+1024], code+bytes(1020))
        self.assertEqual(data[FIRST+1024:FIRST+1024+10352], sound[9226:14214]+sound[22594:27957]+b"\0")
        self.assertFalse(any(data[FIRST+1024+10352:]))
        self.assertEqual(len(payload(code, sound)), LENGTH)
        pin = b"x"*2095
        self.assertEqual(payload(code, sound, pin)[11376:], pin+bytes(865))
        with self.assertRaises(ValueError):
            install(cold, code, sound, pin[:-1])
        for raw in (data, cold[:-1], cold[:-1]+b"1"):
            with self.assertRaises(ValueError):
                install(raw, code, sound)
        for bad in (b"", b"xx", bytes(1028)):
            with self.assertRaises(ValueError):
                install(cold, bad, sound)
        with self.assertRaises(ValueError):
            install(cold, code, sound[:27956])

    def test_install_does_not_imply_survival(self):
        snapshot = b"C 53 1 208384 217600 10352 0 0 "+b"65535 "*8+b"0:422:208384:4988 1:611:213372:5364\n"
        checks = b"Q 111 31 9 422 9 30 9 208384\nQ 1200 1173 9 611 20 1172 20 0\n"
        later = b"".join(b"C %d 1 208384 217600 10352 0 0 " % i+b"65535 "*8+b"\n"
                         for i in range(54, 4101))
        files = {"effects232.tsv": b"50 52 1 10352 208384 213372\n",
                 "voices.tsv": snapshot+later+checks, "ldchk.tsv": b"50 S read ROMG.BIN\n"}

        def run(drive=()):
            return transfer(files.__getitem__, drive, 50, list(range(100, 4101)))
        result = run([["52"]])
        self.assertTrue(result["first"][422]["resident"])
        self.assertFalse(result["first"][611]["resident"])
        with self.assertRaises(ValueError):
            run([["51"]])
        files["ldchk.tsv"] += b"52 S read SND06.BIN\n"
        with self.assertRaises(ValueError):
            run()
        files["ldchk.tsv"] = b"50 S read ROMG.BIN\n"
        for bad in (checks, snapshot+later, snapshot.replace(b"213372", b"213370")+later+checks,
                    snapshot*2+later+checks, snapshot+checks):
            files["voices.tsv"] = bad
            with self.assertRaises(ValueError):
                run()
        files["pinned232.tsv"] = b"50 52 1 10352 208384 213372 423888\n"
        active = (snapshot+later+checks).replace(b"217600", b"215504")
        files["voices.tsv"] = active+b"K 3600 3206 9 623 50 3205 50 423888\n"

        def pinned():
            return transfer(files.__getitem__, [], 50, list(range(100, 4101)), pinned=True)
        self.assertEqual(pinned()["pinned_starts"], [(3600, 0)])
        for bad in (active.replace(b"215504", b"217600", 1),
                    active.replace(b"65535 \n", b"65535 3:51:423880:12\n", 1),
                    active+b"Q 3600 3206 9 623 50 3205 50 0\n"):
            files["voices.tsv"] = bad
            with self.assertRaises(ValueError):
                pinned()
