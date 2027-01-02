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
