from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import audit_host_pcs as audit


class HostPCs(unittest.TestCase):
    def test_coverage_format(self):
        good = b"\0\1" + bytes(0x200000-3) + b"\1"
        digest = hashlib.sha256(good).hexdigest()
        self.assertEqual(audit.read_marks(good, digest), {2, 0x3ffffe})
        for bad in (good[1:], good + b"\0", bytes(len(good)), b"\2" + good[1:], good[:131072]):
            with self.assertRaises(ValueError):
                audit.read_marks(bad, hashlib.sha256(bad).hexdigest())
        with self.assertRaisesRegex(ValueError, "hash"):
            audit.read_marks(good, "0"*64)

    def test_interior_marks_and_aliases(self):
        source = """void f_2(void){P(0x2u);P(0x4u);P(0x6u);{UNHANDLED(0x6);}}
                    void f_4(void){P(0x4u);P(0x8u);{SYSREG();}}
                    void f_8(void){}void f_5(void){}"""
        lift = audit.index([(None, source)])
        self.assertEqual(audit.compare(lift, {2, 4}, set()),
                         dict(marked=2, generated=4, multiple_owners=1, odd_placeholders=1, review={}))
        result = audit.compare(lift, {4, 6, 8, 10}, {4})
        self.assertEqual(result["review"], dict(missing=["0xa"], empty=["0x8"], stubs=["0x4"],
                                                UNHANDLED=["0x6"], SYSREG=["0x8"]))
        with self.assertRaises(ValueError):
            audit.compare(lift, set(), set())

    def test_command_checks_full_object_list_and_fails_on_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = Path(tmp)
            (code / "sh2/c0").mkdir(parents=True)
            (code / "ovl").mkdir()
            (code / "ovl/groups.json").write_text('{"groups":[]}')
            (code / "sh2/objs.txt").write_text("/work/sh2/c0/o.o\n")
            (code / "sh2/stubs.txt").write_text("8\n")
            (code / "sh2/c0/lifted_mem.c").write_text(
                "void f_2(void){P(0x2u);switch(x){case 0:f_4();return;default:BADJUMP(0x2);}}"
                "void f_4(void){P(0x4u);return;}")
            def trace(name, pc):
                blob = bytearray(0x200000)
                blob[pc // 2] = 1
                path = code / name
                path.write_bytes(blob)
                return ["--trace", hashlib.sha256(blob).hexdigest(), str(path)]

            good, gap = trace("clean", 4), trace("gap", 8)
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(audit.main([tmp, *good]), 0)
                self.assertEqual(audit.main([tmp, *good, *gap]), 1)
                row = json.loads(out.getvalue().splitlines()[-1])
                self.assertEqual(row["recordings"], 2)
                self.assertEqual(row["review"], {"missing": ["0x8"], "stubs": ["0x8"]})
                with self.assertRaisesRegex(ValueError, "repeated"):
                    audit.main([tmp, *good, *good])

    def test_reject_invalid_lift(self):
        valid = "void f_2(void){P(0x2u);}"
        for bad in ("", valid*2, valid.replace("f_2", "f_1"), valid.replace("2u", "3u"),
                    valid.replace("2u", "400000u"), valid.replace("P(0x2u);", "SYSREG();")):
            with self.assertRaises(ValueError):
                audit.index([(None, bad)])
