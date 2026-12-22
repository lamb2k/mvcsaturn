"""Private dumps are unnecessary for these build regressions."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

import lift_tables as lt


class LiftTables(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.ops = bytearray(0x100000)
        self.tables = {}
        for key in lt.MAP_FILES:
            (self.out / key).write_text("{}")
        for base, (count, _) in lt.TABLES.items():
            words = [8, -4] + [12] * (count - 2)
            struct.pack_into(f">{count}h", self.ops, base, *words)
            self.tables[f"{base:x}"] = [base + x for x in words]
        self.save("cfg_dyn.json", {"tables": self.tables})
        self.save("split_dyn_n.json", list(lt.SPLITS))

    def save(self, name, value):
        (self.out / name).write_text(json.dumps(value))

    def test_read_signed_duplicate_words(self):
        expected = lt.check_map(self.out, self.ops)
        self.assertEqual(expected[0x70424], {8: 0x70430, -4: 0x70424, 12: 0x70434})

    def test_short_table_even_with_new_cuts(self):
        self.tables["70428"].pop()
        self.save("cfg_dyn.json", {"tables": self.tables})
        with self.assertRaisesRegex(ValueError, "70428"):
            lt.check_map(self.out, self.ops)

    def test_old_cut_on_complete_map(self):
        self.save("table_cuts.json", {"3ff68": 2})
        with self.assertRaisesRegex(ValueError, "3ff68"):
            lt.check_map(self.out, self.ops)

    def test_old_split(self):
        self.save("split_dyn_n.json", list(lt.SPLITS)[1:])
        with self.assertRaisesRegex(ValueError, "0x28810"):
            lt.check_map(self.out, self.ops)

    def test_independent_reference(self):
        from audit_lift import checked_reference
        dest = self.out / "code"
        dest.mkdir()
        self.save("cfg_dyn.json", {"tables": self.tables, "seen": {"70424": 4}})
        lt.copy_map(self.out, dest)
        self.assertEqual(checked_reference(self.out, dest, self.ops)["tables"], self.tables)
        with self.assertRaisesRegex(ValueError, "separate reference"):
            checked_reference(dest, dest, self.ops)
        self.save("cfg_dyn.json", {"tables": self.tables, "seen": {}})
        with self.assertRaisesRegex(ValueError, "seen"):
            checked_reference(self.out, dest, self.ops)
        (dest / "split_dyn_n.json").write_text("[]")
        with self.assertRaisesRegex(ValueError, "missing splits"):
            checked_reference(self.out, dest, self.ops)

    def test_no_partial_map_repair(self):
        dest = self.out / "copy"
        dest.mkdir()
        lt.copy_map(self.out, dest)
        (dest / "mask.txt").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            lt.copy_map(self.out, dest)

    def test_extend_lists_privately(self):
        res, spec, sizes = [self.out / key for key in ("resident", "spec", "sizes")]
        res.write_text("287a2 6f7a0")
        self.save("spec", {"groups": [{"funcs": ["31658", "6f78c"]}]})
        self.save("sizes", {})
        paths = lt.place_splits(self.out, res, spec, sizes)
        self.assertEqual(res.read_text(), "287a2 6f7a0")
        self.assertEqual(Path(paths[0]).read_text().split(), ["287a2", "6f7a0", "28810", "28824"])
        self.assertEqual(json.loads(Path(paths[1]).read_text())["groups"][0]["funcs"],
                         ["31658", "6f78c", "3165e"])
        self.assertEqual(json.loads(Path(paths[2]).read_text()), {"3165e": [256, 256]})
        self.assertEqual(lt.place_splits(self.out, *paths), paths)

    expected = {0x70424: {8: 0x70430, 340: 0x7057c}}
    case = "case 340:R->ccc=fc;f_7057c();return;"
    switch = "switch((s16)d0){case 8:goto L70430;" + case + "default:BADJUMP(0x70424);}"

    def test_bad_switches(self):
        for bad in ("", self.case * 2, self.case.replace("7057c", "7057e")):
            with self.subTest(case=bad), self.assertRaises(ValueError):
                lt.switches(self.switch.replace(self.case, bad), self.expected)

    def test_reuse_checks_actual_link_inputs(self):
        resident = self.out / "sh2"
        resident.mkdir()
        objects = [resident / "dispatch.o"]
        objects[0].write_bytes(b"dispatch")
        (resident / "dispatch.c").write_text("")
        group = self.out / "ovl/g/c0"
        group.mkdir(parents=True)
        self.save("ovl/groups.json", {"groups": [{}]})
        source = group / "lifted_mem.c"
        src_obj = group / "g.o"
        src_obj.write_bytes(b"checked")
        source.write_text(self.switch)
        args = self.out, objects, True, self.expected
        with self.assertRaisesRegex(ValueError, "missing lift bodies"):
            lt.verify(*args, False)
        source.write_text(self.switch + "".join(f"void f_{x:x}(void){{}}" for x in lt.SPLITS))
        with self.assertRaisesRegex(ValueError, "unverified"):
            lt.verify(*args, True)
        self.assertEqual(lt.verify(*args, False), lt.verify(*args, True))
        src_obj.write_bytes(b"swapped")
        with self.assertRaisesRegex(ValueError, "changed"):
            lt.verify(*args, True)
        source.write_text("")
        with self.assertRaisesRegex(ValueError, "missing"):
            lt.verify(*args, False)


class FullLiftAudit(unittest.TestCase):
    cfg = {"seen": {"0": 4}, "tables": {"4": [8, 2, 8]}}
    ops = bytes.fromhex("4efb1002 0004 fffe 0004")
    text = "switch((s16)d1){case 4:goto L8;case -2:f_2();return;default:BADJUMP(0x0);}"

    def test_signed_and_repeated(self):
        from audit_lift import audit
        report = audit(self.cfg, self.ops, [(3, self.text)], {3: [(4, 10)], None: []})
        self.assertEqual((report["word"], report["own_group"]), (1, 1))
        with self.assertRaisesRegex(ValueError, "unavailable"):
            audit(self.cfg, self.ops, [(3, self.text)], {3: [(4, 8)], None: [], 2: [(4, 10)]})

    def test_bad_operand_or_missing_dispatch(self):
        from audit_lift import audit
        for text in ("", self.text.replace("d1", "d2"), self.text.replace("L8", "L6"),
                     self.text.replace("return;", "break;")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                audit(self.cfg, self.ops, [(None, text)])
        with self.assertRaises(ValueError):
            audit(self.cfg, self.ops[:-1]+b"\x06", [(None, self.text)])

    def test_negative_displacement_and_branch_slots(self):
        from audit_lift import audit
        cfg = {"seen": {"8": 4}, "tables": {"0": [8, 2]}}
        ops = bytes.fromhex("6006 4e71 6000 fffc 4ebb00f6")
        text = ("switch((s16)d0){case 0:P(0x0u);f_8();break;"
                "case 4:P(0x4u);f_2();break;default:BADJUMP(0x8);}")
        self.assertEqual(audit(cfg, ops, [(None, text)])["branch"], 1)
        with self.assertRaisesRegex(ValueError, "slot PC"):
            audit(cfg, ops, [(None, text.replace("0x4u", "0x6u"))])
        with self.assertRaisesRegex(ValueError, "padding"):
            audit(cfg, ops.replace(b"\x4e\x71", b"\x00\x00"), [(None, text)])

    def test_overlay_data_and_bounds(self):
        from audit_lift import group_ranges
        data = struct.pack(">4I", 1, 4, 6, 16) + self.ops[4:] + bytes(2)
        body = bytes(8) + data + struct.pack(">HHI", 4, 1, 8)
        header = struct.pack(">4sIII", b"OVLE", 1, 2, len(body))
        image = header.ljust(4096, b"\0") + body.ljust(2048, b"\0")
        self.assertEqual(group_ranges(image, self.ops, 1), {0: [(4, 10)]})
        for pos in (0, 11, 4096 + 8 + 15, 4096 + 8 + 16, 4096 + len(body) - 1):
            bad = bytearray(image)
            bad[pos] ^= 1
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                group_ranges(bad, self.ops, 1)
        with self.assertRaises(ValueError):
            group_ranges(image[:-1], self.ops, 1)

    def test_real_body_required(self):
        from audit_lift import check_bodies
        body = "void f_0(void){" + self.text + "L8:;}"
        with self.assertRaisesRegex(ValueError, "missing switch target"):
            check_bodies([(None, body + "extern void f_2(void);")])
        for empty in ("", "int fz=0,fn=0,fc=0,fv=0,fx=0;\n"):
            with self.assertRaisesRegex(ValueError, "empty switch target"):
                check_bodies([(None, body + "void f_2(void){" + empty + "}")])
        body += "void f_2(void){P(0x2u);return;}"
        self.assertEqual(check_bodies([(None, body)])[0], {0, 2})
        with self.assertRaisesRegex(ValueError, "label"):
            check_bodies([(None, body.replace("L8:;", ""))])

    def test_empty_fetches_require_a_single_recording(self):
        from audit_lift import empty_fetches
        text = "void f_e(void){P(0x10u);{f_16();return;}}void f_16(void){}"
        with tempfile.TemporaryDirectory() as tmp:
            def capture(name, words):
                data = bytearray(131072)
                for pc in words:
                    data[pc // 16] |= 1 << (pc // 2 % 8)
                path = Path(tmp) / name
                path.write_bytes(data)
                return path

            def run(paths, body=text, length=6):
                return empty_fetches([(None, body)], {"seen": {"10": length}}, ["0x16"], paths)

            words = [14, 16, 18, 20, 22]
            split = [capture(str(pc), set(words) - {pc}) for pc in words]
            self.assertEqual(run(split)["edges"][0]["co_fetched"], 0)
            full = capture("all", words)
            self.assertEqual(run([full, *split]), dict(recordings=6, edges=[
                dict(caller="0xe", last="0x10", empty="0x16", co_fetched=1)]))
            for paths in ([], [full, full], [capture("zero", [])]):
                with self.assertRaises(ValueError):
                    run(paths)
            for bad in ("", text.replace("return;", ""), text.replace("P(0x10u);", ""),
                        text.replace("f_e(", "f_d("), text.replace("0x10u", "0x12u")):
                with self.assertRaises(ValueError):
                    run([full], bad)
            for length in (4, 6.0, None):
                with self.assertRaises(ValueError):
                    run([full], length=length)
            full.write_bytes(b"\xff")
            with self.assertRaisesRegex(ValueError, "size"):
                run([full])

    def test_thunk_and_group_routing(self):
        from audit_lift import check_thunks
        cart = bytearray(128)
        names = []
        def put(name, pos, fmt, *values):
            names.append(f"{0x2400000+pos:08x} T _{name}")
            struct.pack_into(">"+fmt, cart, pos, *values)
        put("mvc_ovl_ng", 0, "I", 1)
        put("mvc_ovl_nfn", 4, "I", 1)
        put("mvc_ovl_gst", 8, "2H", 0, 1)
        put("mvc_ovl_off", 12, "H", 2)
        put("mvc_ovl_gkind", 14, "B", 2)
        put("mvc_ovl_gneed16", 16, "H", 1)
        put("f_20", 20, "HH", 0xa000, 0xe4c0)
        put("mvc_thk0", 24, "5H2xH2xI", 0x9004, 0x340c, 0xd102, 0x412b, 9, 64, 0x6016000)
        names.append("06016000 T _mvc_ovl_call")
        header = struct.pack(">4sIII", b"OVLE", 1, 2, 16)
        overlay = header.ljust(4096, b"\0") + bytes(8) + struct.pack(">HHI", 8, 0, 0)
        args = overlay, "\n".join(names), [{"funcs": [0x20], "offs": [2], "need": 16}]
        self.assertEqual(check_thunks(cart, *args), 1)
        for pos in (3, 7, 11, 13, 14, 17, 21, 23, 24, 37, 43):
            bad = cart.copy()
            bad[pos] ^= 1
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                check_thunks(bad, *args)
