"""HOST checks for partner selection with synthetic files only."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class PartnerStagingTests(unittest.TestCase):
    def test_mixed_folder(self):
        path = Path(__file__).with_name("build.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict.fromkeys(("MVC_CODE_OUT", "MVC_DUMPS", "SH2_TOOLS", "JO"), tmp)
            with patch.dict(os.environ, env), patch.object(sys, "argv", [
                    str(path), "--work", tmp, "--no-bgdirty"]):
                stage = runpy.run_path(str(path))["stage_packs"]
            source = root / "packs"
            source.mkdir()
            header = b"MVT6" + bytes(52) + b"\x01" + bytes(7)
            for num in (9, 52, 53, 54, 55, 56, 57, 58):
                (source / f"MX{num:02d}.BIN").write_bytes(header + bytes([num]))
            (source / "ST01.BIN").write_bytes(b"stage")
            for selected in (None, "MX52.BIN", "MX53.BIN", "MX54.BIN"):
                out = root / str(selected)
                out.mkdir()
                digest = hashlib.sha256((source / selected).read_bytes()).hexdigest() if selected else None
                stage(source, out, selected, digest, "1", False)
                expected = {"ST01.BIN", "MX09.BIN"} | ({selected} if selected else set())
                self.assertEqual({p.name for p in out.iterdir()}, expected)
            with self.assertRaisesRegex(SystemExit, "changed during staging"):
                stage(source, out, "MX53.BIN", digest, "1", False)
            pair = root / "paired"
            pair.mkdir()
            first = hashlib.sha256((source / "MX53.BIN").read_bytes()).hexdigest()
            second = hashlib.sha256((source / "MX52.BIN").read_bytes()).hexdigest()
            stage(source, pair, "MX53.BIN", first, "1", False, extra_sha=second)
            self.assertEqual({p.name for p in pair.iterdir()},
                             {"ST01.BIN", "MX09.BIN", "MX52.BIN", "MX53.BIN"})
            pure = root / "pure-fur"
            pure.mkdir()
            mx57 = hashlib.sha256((source / "MX57.BIN").read_bytes()).hexdigest()
            stage(source, pure, "MX53.BIN", first, "1", False, extra_sha=mx57, extra_name="MX57.BIN")
            self.assertEqual({p.name for p in pure.iterdir()},
                             {"ST01.BIN", "MX09.BIN", "MX53.BIN", "MX57.BIN"})
            with self.assertRaisesRegex(SystemExit, "MX57.BIN changed"):
                stage(source, pure, "MX53.BIN", first, "1", False, extra_sha=second, extra_name="MX57.BIN")
            jubilee = root / "jubilee"
            jubilee.mkdir()
            mx58 = hashlib.sha256((source / "MX58.BIN").read_bytes()).hexdigest()
            with self.assertRaisesRegex(SystemExit, "MX30.BIN changed"):
                stage(source, jubilee, "MX53.BIN", first, "1", False, extra_sha=mx58, extra_name="MX58.BIN")
            jug = root / "juggernaut"
            jug.mkdir()
            other = hashlib.sha256((source / "MX56.BIN").read_bytes()).hexdigest()
            stage(source, jug, "MX53.BIN", first, "1", False, extra_sha=other, extra_name="MX56.BIN")
            self.assertEqual({p.name for p in jug.iterdir()},
                             {"ST01.BIN", "MX09.BIN", "MX56.BIN", "MX53.BIN"})
            with self.assertRaisesRegex(SystemExit, "unknown second"):
                stage(source, jug, "MX53.BIN", first, "1", False, extra_sha=other, extra_name="MX55.BIN")
            with self.assertRaisesRegex(SystemExit, "MX56.BIN changed"):
                stage(source, jug, "MX53.BIN", first, "1", False, extra_sha=second, extra_name="MX56.BIN")
            (source / "MX56.BIN").unlink()
            with self.assertRaisesRegex(SystemExit, "MX56.BIN changed"):
                stage(source, jug, "MX53.BIN", first, "1", False, extra_sha=other, extra_name="MX56.BIN")
            for name in ("MX52.BIN", "MX53.BIN"):
                self.assertEqual((pair / name).read_bytes(), (source / name).read_bytes())
            with self.assertRaisesRegex(SystemExit, "MX52.BIN changed"):
                stage(source, pair, "MX53.BIN", first, "1", False, extra_sha=first)
            with self.assertRaisesRegex(SystemExit, "MX53.BIN changed"):
                stage(source, pair, "MX53.BIN", second, "1", False, extra_sha=second)
            with self.assertRaisesRegex(SystemExit, "second partner slot"):
                stage(source, pair, "MX54.BIN", digest, "1", False, extra_sha=second)
            # A leftover destination file must never count as a fresh source.
            (source / "MX52.BIN").unlink()
            with self.assertRaisesRegex(SystemExit, "MX52.BIN changed"):
                stage(source, pair, "MX53.BIN", first, "1", False, extra_sha=second)
            (source / "MX09.BIN").write_bytes(b"MVT6")
            with self.assertRaisesRegex(SystemExit, "table layout"):
                stage(source, out, None, None, "1", False)

    def test_windows_case_aliases(self):
        path = Path(__file__).with_name("build.py")
        env = dict.fromkeys(("MVC_CODE_OUT", "MVC_DUMPS", "SH2_TOOLS", "JO"), ".")
        with patch.dict(os.environ, env), patch.object(sys, "argv", [
                str(path), "--work", ".", "--no-bgdirty"]):
            stage = runpy.run_path(str(path))["stage_packs"]
        aliases = [Path("mx55.bin"), Path("Mx53.Bin"), Path("mx56.bin"), Path("mx57.bin"), Path("mx58.bin")]
        with patch.object(Path, "glob", side_effect=[[], aliases]), \
                patch("shutil.copyfile") as copy:
            stage(Path("packs"), Path("disc"), None, None, "1", False)
            copy.assert_not_called()

    def rejection(self, *flags):
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("build.py")), *flags],
            text=True, capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_pair_requires_explicit_mode_two(self):
        for flags in ([], ["--cflag=-DMVC_PARTNER_ART=3"]):
            with self.subTest(flags=flags):
                self.assertIn("requires --cflag=-DMVC_PARTNER_ART=2",
                              self.rejection("--partner-with-soldier", *flags))

    def test_mode_two_pins_are_distinct(self):
        # With no --packs, the real CLI must stop and identify the required file.
        mode = "--cflag=-DMVC_PARTNER_ART=2"
        single = self.rejection(mode)
        pair = self.rejection(mode, "--partner-with-soldier")
        for error in (single, pair):
            self.assertIn("verified MX53.BIN", error)
        self.assertIn("1f609a668c2d901483b2a8152d11e5d1ec3520c869d334dba88b2f9a52213ab2", single)
        self.assertIn("9318950e5214886b3ab6b264358d37f32e5b7885db4f8fb15be9a05629226224", pair)
        self.assertNotIn("--with-soldier", single)
        self.assertIn("--with-soldier", pair)

    def test_pure_fur_requires_paired_mx53_and_its_own_slot(self):
        mode, flag = "--cflag=-DMVC_PARTNER_ART=2", "--partner-pure-fur"
        self.assertIn("requires --partner-with-soldier", self.rejection(mode, flag))
        for other in ("--partner-second", "--partner-juggernaut"):
            self.assertIn("not allowed", self.rejection(mode, flag, other))
        err = self.rejection(mode, "--partner-with-soldier", flag)
        self.assertIn("verified MX57.BIN", err)
        self.assertIn("b8e26843b333fddbe209e0f5c290f0e94430cb8ca60c5377591cc8a586d845ea", err)

    def test_jubilee_requires_paired_mx53_and_its_own_slot(self):
        mode, flag = "--cflag=-DMVC_PARTNER_ART=2", "--partner-jubilee"
        self.assertIn("requires --partner-with-soldier", self.rejection(mode, flag))
        for other in ("--partner-second", "--partner-juggernaut", "--partner-pure-fur"):
            self.assertIn("not allowed", self.rejection(mode, flag, other))
        err = self.rejection(mode, "--partner-with-soldier", flag)
        self.assertIn("verified MX58.BIN", err)
        self.assertIn("576b15aea1200c70fbfa1fad349962d8241bab51656b054c4ce63988d4dbaada", err)

    def test_juggernaut_excludes_arthur_and_requires_paired_mx53(self):
        mode, flag = "--cflag=-DMVC_PARTNER_ART=2", "--partner-juggernaut"
        self.assertIn("requires --partner-with-soldier", self.rejection(mode, flag))
        self.assertIn("not allowed", self.rejection(mode, flag, "--partner-second"))
        err = self.rejection(mode, "--partner-with-soldier", flag)
        self.assertIn("verified MX56.BIN", err)
        self.assertIn("db6500d11ffd8ed10b150465a79829024b1c32d4adc0bc3f494fc9b4acb569ae", err)

    def test_second_slot_requires_both_pins(self):
        mode = "--cflag=-DMVC_PARTNER_ART=2"
        self.assertIn("requires --partner-with-soldier", self.rejection(mode, "--partner-second"))
        self.assertIn("use --partner-second", self.rejection("--cflag=-DMVC_PARTNER_SECOND=1"))
        err = self.rejection(mode, "--partner-with-soldier", "--partner-second")
        self.assertIn("expanded MX52.BIN", err)
        self.assertIn("f28f20dd9f0a4468dc4f4ce1e040b51b48dcdb51d79902abee122ddbd48d03e4", err)

    def test_duplicate_selection_fails(self):
        mode = "--cflag=-DMVC_PARTNER_ART=2"
        self.assertIn("Use one MVC_PARTNER_ART", self.rejection(mode, mode, "--partner-with-soldier"))
