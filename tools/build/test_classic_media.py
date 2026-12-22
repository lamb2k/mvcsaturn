"""Test with generated media and an independent track list."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import classic_media as cm


class ClassicMedia(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.work = Path(d.name) / "build"
        self.work.mkdir()
        self.music = self.work.parent / "prior audio"
        self.music.mkdir()

    def test_prompt(self):
        data = bytes(0x5521) + b" FREE PLAY@ " + bytes(40)
        ee = bytes(128)
        with self.assertRaises(ValueError):
            cm.prompt(data, ee)
        with patch.object(cm, "PROGRAM", hashlib.sha256(data).hexdigest()), \
                patch.object(cm, "FREE_PLAY_EE", hashlib.sha256(ee).hexdigest()):
            self.assertEqual(cm.prompt(data, ee), bytes(0x5521) + b"PRESS START@" + bytes(40))
            with self.assertRaisesRegex(ValueError, "EEPROM"):
                cm.prompt(data, ee[:-1])
            with self.assertRaisesRegex(ValueError, "program"):
                cm.prompt(data[:-1], ee)
            with patch.object(cm, "PROGRAM", hashlib.sha256(ee).hexdigest()):
                with self.assertRaisesRegex(ValueError, "unexpected"):
                    cm.prompt(ee, ee)

    def test_tracks(self):
        rows = []
        for n in range(2, 68):
            blob = bytes([n]) * 2352
            rows.append("2352 " + hashlib.sha256(blob).hexdigest() + "\n")
            (self.music / f"t{n:02d}.raw").write_bytes(blob)
        with patch.object(cm, "AUDIO", hashlib.sha256("".join(rows).encode()).hexdigest()):
            names = cm.audio_paths(self.music, self.work)
            self.assertEqual([p.as_posix() for p in names],
                             [f"../prior audio/t{i:02d}.raw" for i in range(2, 68)])
            with patch("classic_media.os.path.relpath", side_effect=ValueError):
                with self.assertRaisesRegex(ValueError, "same drive"):
                    cm.audio_paths(self.music, self.work)
            with patch("classic_media.os.path.relpath", return_value=str(self.music / "t02.raw")):
                with self.assertRaisesRegex(ValueError, "unusable"):
                    cm.audio_paths(self.music, self.work)
            last = self.music / "t67.raw"
            last.write_bytes((self.music / "t02.raw").read_bytes())
            with self.assertRaisesRegex(ValueError, "differs"):
                cm.audio_paths(self.music, self.work)
            last.unlink()
            with self.assertRaisesRegex(ValueError, "exactly"):
                cm.audio_paths(self.music, self.work)
