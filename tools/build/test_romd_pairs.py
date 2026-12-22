import hashlib
import unittest

import romd_pairs as rp


class TestPairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = hashlib.shake_256(b"fixture").digest(4194304)
        cls.base = bytearray(b"X" * (3840*2048))
        for page in range(1024):
            cls.base[page*6144:page*6144+4096] = cls.program[page*4096:page*4096+4096]

    def test_option_requires_paired_media(self):
        from pathlib import Path
        import subprocess
        import sys
        for flags, error in [(["--cflag=-DMVC_ROMD_PAIRS=3840"], "use --romd-pairs"),
                             (["--romd-pairs"], "1 KiB fill slots"),
                             (["--romd-pairs", "--rom-demand", "--rom-pack", "x",
                               "--rom-chars", "y", "--gran-pages", "1",
                               "--gran-fill-pages", "1", "--gran-fill-unit", "8"], "1 KiB fill slots")]:
            run = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("build.py")), *flags],
                                 text=True, capture_output=True, timeout=15)
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn(error, run.stderr)

    def test_all_pages(self):
        data = self.base.copy()
        info = rp.append_windows(data, self.program)
        self.assertEqual(info["first_sector"], 3840)
        self.assertEqual(info["sectors"], 1024)
        self.assertEqual(data[:len(self.base)], self.base)
        self.assertEqual(len(data), 4864*2048)
        self.assertEqual(hashlib.sha256(data[len(self.base):]).hexdigest(), info["sha256"])
        for page in range(1024):
            start = (3840+page)*2048
            middle = page*4096+2048
            self.assertEqual(data[start:start+2048], self.program[middle-1024:middle+1024])
        with self.assertRaises(ValueError):
            rp.append_windows(data, self.program)

    def test_fails_before_appending(self):
        for pos in (0, 1024, 2048, 1023*6144+4095):
            data = self.base.copy()
            data[pos] ^= 1
            with self.assertRaises(ValueError):
                rp.append_windows(data, self.program)
            self.assertEqual(len(data), len(self.base))
        with self.assertRaises(ValueError):
            rp.append_windows(self.base[:-1], self.program)
        with self.assertRaises(ValueError):
            rp.append_windows(self.base.copy(), self.program[:-1])
