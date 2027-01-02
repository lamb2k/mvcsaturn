import struct
import unittest

from compare import RECORD, STEP
from stage_transfer import SLICES, report, results


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.trace = {"step.tsv": (" ".join(STEP)+"\n"+"".join(
            f"{i} {i+100 if i else 10}"+" 0"*(len(STEP)-2)+"\n" for i in range(4001))).encode(),
            "delivery110.tsv": f"12 60 938 {0x3f1226} 274432\n".encode(),
            "ldchk.tsv": b"".join(f"{t} S read ROMG.BIN {a} {n} {n*2048} same ".encode()+value+b"\n"
                                  for t, (a, n, value) in zip((28, 42, 45), SLICES))}
        raw = bytearray(2*RECORD)
        struct.pack_into(">I", raw, 4, 12)
        struct.pack_into(">I", raw, RECORD+4, 60)
        for base in (0, RECORD):
            struct.pack_into(">HH", raw, base+40, 1, 619*16)
        struct.pack_into(">HH", raw, 48, 2, 620*16)
        self.trace["ranks.bin"] = raw
        self.drive = ["12 0 8 seek 53142 37781 150 73 0 73 0 0 0 0 60 cut 60052c4",
                      "60 0 8 seek 37839 53142 4 30 0 30 0 0 0 0 72 done 60052c4"]

    def test_one_read_ahead_window(self):
        r = report(self.trace.__getitem__, self.drive)
        self.assertEqual((r["read_fields"], r["verification_fields"]), (17, 15))
        for drive in [[], self.drive[:1], self.drive*2,
                      [self.drive[0], self.drive[1].replace("37839", "37838")]]:
            with self.assertRaises(ValueError):
                report(self.trace.__getitem__, drive)

    def test_opening_read(self):
        struct.pack_into(">I", self.trace["ranks.bin"], RECORD+4, 76)
        self.trace["opening113.tsv"] = b"60 76 1 9304 207872 212188"
        self.trace["ldchk.tsv"] += b"74 S read SND06.BIN 2 5 10240 same abc\n"
        self.drive[1] = "60 0 8 seek 37839 13786 5 31 31 0 0 0 0 0 75 done 60052c4"
        voices = (b"C 77 1 207872 218112 9304 0 0 " + b"65535 " * 8 +
                  b"0:481:207872:4316 1:422:212188:4988\n")
        voices += b"".join(
            f"{kind} {field} 32 4 {clip} 100 30 100 {addr}\n".encode()
            for clip, field, addr in ((422, 130, 212188), (481, 147, 207872))
            for kind in ("Q", "K"))
        self.trace["voices.tsv"] = voices
        def check():
            return report(self.trace.__getitem__, self.drive, opening=True)["opening"]
        self.assertEqual(check()["starts"], {422: 130, 481: 147})
        for bad in (voices.replace(b"207872", b"0"), voices.replace(b"30 100", b"30 101"),
                    voices.split(b"Q 147")[0], voices.split(b"\n", 1)[1],
                    voices.replace(b"1:422:", b"1:423:"), voices.replace(b"Q 130", b"K 130")):
            self.trace["voices.tsv"] = bad
            with self.assertRaises(ValueError):
                check()
        self.trace["voices.tsv"] = voices
        original = self.drive[1]
        for bad in (original.replace("13786", "13787"), original.replace("done", "cut"),
                    original.replace("75 done", "85 done")):
            self.drive[1] = bad
            with self.assertRaises(ValueError):
                check()
        self.drive[1] = original
        self.trace["ldchk.tsv"] = self.trace["ldchk.tsv"].replace(b"10240", b"8192")
        with self.assertRaises(ValueError):
            check()

    def test_extended_transfer(self):
        struct.pack_into(">I", self.trace["ranks.bin"], RECORD+4, 86)
        self.trace["opening117.tsv"] = b"60 86 1 14668 207872 212188 217176"
        self.trace["ldchk.tsv"] += (b"74 S read SND06.BIN 2 5 10240 same abc\n"
                                    b"84 S read SND06.BIN 7 7 14336 same def\n")
        self.drive[1:] = ["60 0 8 seek 37839 13786 5 31 31 0 0 0 0 0 74 done 60052c4",
                          "75 0 8 next 13791 13791 7 33 33 0 0 0 0 0 84 done 60052c4"]
        self.trace["voices.tsv"] = (b"C 87 1 207872 218112 14668 0 0 " + b"65535 " * 8 +
                                    b"0:481:207872:4316 1:422:212188:4988 2:611:217176:5364\n")
        self.trace["voices.tsv"] += b"".join(
            f"{kind} {field} 32 4 {clip} 100 30 100 {addr}\n".encode()
            for clip, field, addr in ((422, 130, 212188), (481, 147, 207872), (611, 656, 217176))
            for kind in ("Q", "K"))
        result = report(self.trace.__getitem__, self.drive, extended=True)
        self.assertEqual(result["opening"]["starts"][611], 656)
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True, unused=True)
        voices = self.trace["voices.tsv"]
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True, later=True)
        self.trace["voices.tsv"] = voices.replace(b" 656 ", b" 701 ")
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True)
        opening = report(self.trace.__getitem__, self.drive, extended=True, later=True)["opening"]
        self.assertEqual(opening["first_later_check"], 701)
        self.assertNotIn(611, opening["starts"])
        self.trace["voices.tsv"] = voices.split(b"Q 656")[0]
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True, later=True)
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True)
        result = report(self.trace.__getitem__, self.drive, extended=True, unused=True)
        self.assertNotIn(611, result["opening"]["starts"])
        self.trace["voices.tsv"] = voices
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive[:-1], extended=True)
        self.trace["ldchk.tsv"] = self.trace["ldchk.tsv"].replace(b"14336", b"8192")
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive, extended=True)

    def test_bad_parts(self):
        data = self.trace["ldchk.tsv"]
        for raw in (data+data, data.replace(b"same", b"bad"), data.replace(b"931", b"929"),
                    data.replace(b"71680", b"71679"), data.replace(b"cef69", b"0ef69"),
                    data.replace(b"42 S", b"20 S")):
            with self.assertRaises(ValueError):
                results(raw, 12, 60)

    def test_invalid_handoff(self):
        self.trace["delivery110.tsv"] = b"12 60 938 0 274432\n"
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive)

    def test_prefetch_and_retirement(self):
        self.drive[0] = self.drive[0].replace("12 0", "13 0")
        self.drive[1] = self.drive[1].replace("37839", "37877")
        result = report(self.trace.__getitem__, self.drive)
        self.assertEqual((result["extra_sectors"], result["retired"]), (38, 1))
        struct.pack_into(">HH", self.trace["ranks.bin"], RECORD+48, 2, 620*16)
        with self.assertRaises(ValueError):
            report(self.trace.__getitem__, self.drive)
