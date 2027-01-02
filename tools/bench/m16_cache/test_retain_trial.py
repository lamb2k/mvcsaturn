import struct
import unittest

from action_trial import digest
from clusters import PACKED_PUT
from compare import LOAD, PUT, RECORD, STEP
from retain_trial import audit_calls, fight_window, transfer


def history(direct=False):
    raw = bytearray()
    def record(index, t, op, arg, offset, n, dst, hit):
        pair = bytearray(2*RECORD)
        step = 1 if t <= 20 else 400
        struct.pack_into(">10I", pair, 0, index, t, step, op, arg, offset, n, dst, 0, PACKED_PUT)
        struct.pack_into(">10I", pair, RECORD, index, t+1, step, 0, arg, 0, 0, 0, hit, 0)
        raw.extend(pair)
    if direct:
        record(1, 9, LOAD, 1089, 0, 2048, 128, 0)
    record(1+direct, 20, PUT, 0x2442, 0x202369ec if direct else 0x2ee504, 0, 0, 0)
    record(2+direct, 31, LOAD, 5, 1024, 1024, 128, 1)
    record(3+direct, 35, LOAD, 6, 0, 1024, 128, 0)
    record(4+direct, 37, LOAD, 7, 0, 1024, 128, 1)
    return raw


class TrialTest(unittest.TestCase):
    def setUp(self):
        self.raw = history()
        self.log = (b"install 20 1 1 0 0 0\nready 21 1 1 0 0 0\n"
                    b"hit 32 400 2 11 128 0\nmiss 36 400 3 12 128 0\npass 38 400 4 14 128 1\n")
        self.block = bytes(8192)
        self.transfer = b"19 S read ROMD.BIN 5412 4 8192 same %x\n" % digest(self.block)
        self.spans = [(10, 18, "first_data", (5512, 4))]

    def test_terminal_field(self):
        def row(i, field):
            return ("%d %d" % (i, field) + " 0"*(len(STEP)-2) + "\n").encode()
        raw = (" ".join(STEP)+"\n").encode() + b"".join(row(i, i+1) for i in range(4001))
        self.assertFalse(fight_window(lambda name: raw)[1])
        clipped, extra = fight_window(lambda name: raw+row(4001, 4001))
        self.assertTrue(extra)
        self.assertEqual(clipped("step.tsv"), raw)
        for tail in (row(4001, 4002), row(4000, 4001), row(4001, 4001)*2):
            with self.assertRaises(ValueError):
                fight_window(lambda name: raw+tail)

    def test_all_paths(self):
        report = audit_calls(self.raw, self.log, (11,), 19, 30, True)
        self.assertEqual(report["copy_fields"], 1)
        self.assertEqual(report["served"], [(399, 11)])
        self.assertEqual(transfer(self.transfer, self.spans, 100, self.block, 9, 25), 19)

    def test_control_cannot_serve(self):
        control = self.log.replace(b"install", b"control")
        with self.assertRaises(ValueError):
            audit_calls(self.raw, control, (11,), 19, 30, False)
        copy = control[:control.index(b"hit")]
        self.assertFalse(audit_calls(self.raw, copy, (11,), 19, 30, False)["served"])

    def test_direct(self):
        data = history(True)
        first = b"direct 10 1 1 0 0 0\nresident 20 1 2 0 0 0\n"
        marks = first + (b"hit 32 400 3 11 128 0\nmiss 36 400 4 12 128 0\n"
                         b"pass 38 400 5 14 128 1\n")
        report = audit_calls(data, marks, (11,), 19, 30, True, direct=True)
        self.assertEqual(report["copy_fields"], 0)
        self.assertEqual(report["load_indices"], [1])
        passive = first.replace(b"direct", b"passive")
        self.assertFalse(audit_calls(data, passive, (11,), 19, 30, False, direct=True)["served"])
        for bad in (marks.replace(b"direct", b"install"), marks.replace(b"10 1", b"9 1"),
                    marks.replace(b"resident 20", b"resident 21"), marks.replace(b"1 2 ", b"1 3 ")):
            with self.assertRaises(ValueError):
                audit_calls(data, bad, (11,), 19, 30, True, direct=True)
        for offset, wrong in ((16, 1090), (RECORD+32, 1), (2*RECORD+20, 0x2ee504)):
            modified = bytearray(data)
            struct.pack_into(">I", modified, offset, wrong)
            with self.assertRaises(ValueError):
                audit_calls(modified, marks, (11,), 19, 30, True, direct=True)

    def test_guard_calls(self):
        for bad in (b"", self.log*2, self.log.replace(b"hit", b"pass"),
                    self.log.replace(b"11 128", b"12 128"), self.log.replace(b"miss", b"hit"),
                    self.log.replace(b"ready 21", b"ready 25")):
            with self.assertRaises(ValueError):
                audit_calls(self.raw, bad, (11,), 19, 30, True)
        with self.assertRaises(ValueError):
            audit_calls(self.raw, self.log, (11,), 19, 32, True)

    def test_bad_source(self):
        for rows in (self.transfer*2, self.transfer.replace(b"same", b"bad"),
                     self.transfer.replace(b"8192", b"8191"), self.transfer[:-3]):
            with self.assertRaises(ValueError):
                transfer(rows, self.spans, 100, self.block, 9, 25)
        with self.assertRaises(ValueError):
            transfer(self.transfer, self.spans+[(20, 21, "cut_data", (5514, 2))],
                     100, self.block, 9, 25)


if __name__ == "__main__":
    unittest.main()
