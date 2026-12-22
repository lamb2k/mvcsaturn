"""Exercise the real offline packer with synthetic bytes and no game files."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


class RomPackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.program = bytearray(4 * 1024 * 1024)
        self.bits = bytearray(len(self.program) // 8)

    def mark(self, page, g, byte=1):
        start = page * 4096 + g * 64
        self.program[start:start+64] = bytes([byte]) * 64
        self.bits[start // 8] = 1

    def pack(self, *args, error=None):
        prog, bits = self.root / "prog", self.root / "bits"
        prog.write_bytes(self.program)
        bits.write_bytes(self.bits)
        dest = self.root / ("out" + str(len(list(self.root.iterdir()))))
        self.last_pack = dest
        proc = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("rompack.py")),
             "--prog", str(prog), "--census", str(bits), "--out", str(dest), *args],
            capture_output=True, text=True)
        if error:
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(error, proc.stderr)
            self.assertFalse(dest.exists())
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        info = json.loads((dest / "rompack.json").read_text())
        bases = info["base_bytes"]
        binary = struct.unpack("<1024i", (dest / "rompack.tab").read_bytes())
        self.assertEqual(binary, tuple(-2**31 if b is None else b for b in bases))
        data = (dest / "rompack.bin").read_bytes()
        allowed = (dest / "rompack.allow").read_bytes()
        self.assertEqual(len(data), len(self.program))
        for k in range(65536):
            pos = k * 8
            selected = bool(self.bits[pos])
            self.assertEqual(allowed[pos:pos+8], bytes([255 if selected else 0]) * 8)
            if selected:
                p, g = divmod(k, 64)
                offset = bases[p] + g * 64
                n = 128 if g == 63 and p != 1023 else 64
                self.assertGreaterEqual(offset, 0)
                self.assertEqual(data[offset:offset+n], self.program[k*64:k*64+n])
        return bases, info["stats"], (dest / "rompack_marks.bin").read_bytes()

    def test_exact_rows_only_and_default_unchanged(self):
        for p in range(4):
            self.mark(p, 62 if p != 2 else 61, 8 if p == 3 else 7)
        old, stats, marks = self.pack()
        self.assertEqual(old[:4], [-3968, -3904, -3776, -3776])
        self.assertNotIn("shared_granules", stats)
        self.assertEqual(marks, bytes([1]) + bytes(1023))
        new, stats, _ = self.pack("--share-identical")
        self.assertEqual(new[0], new[1])
        self.assertEqual(stats["shared_granules"], 1)
        self.assertEqual(stats["stored_granules"], 3)
        self.assertIsNone(new[4])

    def test_tail_byte_and_final_page(self):
        for p in (0, 2, 4, 1023):
            self.mark(p, 63)
        self.program[5*4096+63] = 2
        bases, stats, _ = self.pack("--share-identical")
        self.assertEqual(bases[0], bases[2])
        self.assertNotEqual(bases[0], bases[4])
        self.assertEqual(stats["shared_granules"], 2)
        self.assertEqual(stats["stored_granules"], 5)

    def test_overflow_checked_before_initial_placement(self):
        for g in range(64):
            self.mark(0, g)
        self.pack("--arena-pages", "1", "--share-identical", error="NO-GO")
        self.pack("--arena-pages", "1", error="NO-GO")

    def test_shared_rows_can_fit_full_arena(self):
        for p in range(65):
            self.mark(p, 0)
        self.pack("--arena-pages", "1", error="NO-GO")
        _, stats, _ = self.pack("--arena-pages", "1", "--share-identical")
        self.assertEqual(stats["stored_granules"], 1)
        self.assertEqual(stats["shared_granules"], 64)

    def test_overlap_joins_boundary_chain_without_expanding_permissions(self):
        for p in range(3):
            self.mark(p, 63, p + 1)
            self.mark(p + 1, 0, p + 5)
        bases, stats, _ = self.pack("--share-overlap")
        self.assertEqual(stats["joined_tails"], 3)
        self.assertEqual(stats["stored_granules"], 6)
        self.assertEqual(bases[:4], [-4032, 64, 4160, 8256])

    def test_partial_overlap_and_conflict(self):
        self.mark(0, 1, 5)
        self.mark(0, 2, 6)
        self.mark(1, 8, 6)
        self.mark(1, 9, 7)
        self.mark(2, 0, 5)
        self.mark(2, 1, 8)  # same first unit but conflicts on the second
        bases, stats, _ = self.pack("--share-overlap")
        self.assertEqual(stats["stored_granules"], 5)
        self.assertEqual(bases[0]+2*64, bases[1]+8*64)
        self.assertNotEqual(bases[0]+64, bases[2])

    def test_overlap_full_arena_and_bounds(self):
        for g in range(64):
            self.mark(1023, g, g + 1)
        self.mark(0, 62, 64)
        self.pack("--arena-pages", "1", "--share-identical", error="NO-GO")
        _, stats, _ = self.pack("--arena-pages", "1", "--share-overlap")
        self.assertEqual(stats["stored_granules"], 64)
        self.mark(0, 62, 99)
        self.pack("--arena-pages", "1", "--share-overlap", error="NO-GO")
        self.pack("--granule", "32", "--share-overlap", error="overlap sharing requires")

    def test_extend_layout_moves_only_conflicting_singleton(self):
        self.mark(0, 0, 8)
        self.mark(1, 62, 7)
        self.mark(2, 0, 6)
        old, _, marks = self.pack()
        source = self.last_pack
        self.mark(0, 1, 5)
        bases, stats, updated = self.pack("--extend-layout", str(source))
        self.assertEqual(stats["moved_rows"], 1)
        self.assertEqual(bases[:3], [old[0], (3-62)*64, old[2]])
        self.assertEqual(marks, updated)
        self.mark(0, 1, 7)
        same, stats, _ = self.pack("--extend-layout", str(source))
        self.assertEqual(same, old)
        self.assertEqual(stats["moved_rows"], 0)

    def test_extend_layout_rejects_conflict_and_stale_data(self):
        self.mark(0, 0, 3)
        self.mark(0, 1, 4)
        self.mark(1, 63, 8)  # implicit tail is a fixed cell
        self.pack()
        source = str(self.last_pack)
        self.mark(0, 3, 6)
        self.pack("--extend-layout", source, error="conflicting fixed")
        self.pack("--extend-layout", source, "--move-expanded", error="conflicting fixed")
        self.bits[3*8] = 0
        self.program[2*4096] ^= 1
        self.pack("--extend-layout", source, error="baseline payload")
        self.program[2*4096] ^= 1
        self.bits[0] = 0
        self.pack("--extend-layout", source, error="dropped baseline")

    def test_move_expanded_preserves_boot_and_unrelated_rows(self):
        self.pack("--move-expanded", error="requires --extend-layout")
        self.mark(0, 0, 1)
        self.mark(0, 1, 2)
        self.mark(1, 0, 3)
        self.mark(1, 1, 4)
        self.mark(2, 0, 5)
        self.mark(2, 1, 6)
        old, _, _ = self.pack()
        source = self.last_pack
        self.mark(1, 2, 7)
        self.pack("--extend-layout", str(source), error="conflicting fixed")
        new, stats, _ = self.pack("--extend-layout", str(source), "--move-expanded")
        self.assertEqual(stats["moved_rows"], 1)
        self.assertEqual(new[:3], [old[0], 6*64, old[2]])
        self.mark(1, 63, 8)
        self.pack("--arena-pages", "1", "--extend-layout", str(source),
                  "--move-expanded", error="no room for expanded row")

    def test_move_conflict_pins_growing_row_and_checks_old_data(self):
        self.pack("--move-conflict", error="requires --extend-layout")
        for page in range(4):
            for g in range(2):
                self.mark(page, g, page*2+g+1)
        old, _, _ = self.pack()
        source = self.last_pack
        args = ("--extend-layout", str(source), "--move-conflict")
        self.mark(1, 2, 9)
        self.pack("--extend-layout", str(source), error="conflicting fixed")
        new, stats, _ = self.pack(*args)
        self.assertEqual(stats["moved_rows"], 1)
        self.assertEqual(new[:4], [old[0], old[1], 8*64, old[3]])
        self.mark(1, 4, 10)
        self.pack(*args, error="multiple conflicting rows")
        self.mark(2, 0, 42)
        self.pack(*args, error="baseline payload mismatch")

    def test_one_conflict_preserves_unrelated_singletons(self):
        self.pack("--one-conflict", error="requires --extend-layout")
        for p in range(2):
            self.mark(p, 0, 1 + 2*p)
            self.mark(p, 1, 2 + 2*p)
        self.mark(2, 0, 5)
        self.mark(3, 0, 6)
        old, _, _ = self.pack()
        self.assertEqual(old[:4], [0, 128, 256, 320])
        args = ("--extend-layout", str(self.last_pack))
        self.mark(0, 2, 7)
        self.mark(0, 3, 10)
        _, stats, _ = self.pack(*args, "--move-conflict")
        self.assertEqual(stats["moved_rows"], 3)
        bases, stats, _ = self.pack(*args, "--one-conflict")
        self.assertEqual(bases[:4], [0, 384, 256, 320])
        self.assertEqual(stats["moved_rows"], 1)
        self.mark(0, 4, 8)
        self.pack(*args, "--one-conflict", error="multiple conflicting rows")
        self.mark(3, 0, 17)
        self.pack(*args, "--one-conflict", error="baseline payload mismatch")

    def test_one_conflict_counts_singleton_and_preserves_tail(self):
        self.mark(0, 0, 1)
        self.mark(0, 1, 2)
        self.mark(1, 63, 3)
        self.mark(3, 0, 4)
        old, _, _ = self.pack()
        args = ("--extend-layout", str(self.last_pack), "--one-conflict")
        self.mark(0, 4, 9)
        bases, stats, _ = self.pack(*args)
        self.assertEqual(bases[:3], old[:3])
        self.assertNotEqual(bases[3], old[3])
        self.assertEqual(stats["moved_rows"], 1)

    def test_move_conflict_no_space_or_boot_displacement(self):
        for page in range(32):
            self.mark(page, 0, page*2+1)
            self.mark(page, 1, page*2+2)
        self.pack("--arena-pages", "1")
        source = self.last_pack
        self.mark(1, 2, 77)
        self.pack("--arena-pages", "1", "--extend-layout", str(source),
                  "--move-conflict", error="no room for conflicting row")
        # The larger second row packs before boot. Its new fourth cell
        # would overwrite boot, which must remain fixed.
        self.bits[:] = bytes(len(self.bits))
        for g in (0, 1):
            self.mark(0, g, g+1)
        for g in (0, 1, 2):
            self.mark(1, g, g+5)
        bases, _, _ = self.pack()
        self.assertEqual(bases[:2], [192, 0])
        self.mark(1, 3, 17)
        self.pack("--extend-layout", str(self.last_pack), "--move-conflict",
                  error="conflicting fixed")

    def test_extend_layout_keeps_shared_displaced_cell(self):
        for p in range(63):
            self.mark(p, 0, p+1)
        self.mark(63, 0, 2)
        old, _, _ = self.pack("--arena-pages", "1", "--share-identical")
        self.assertEqual(old[1], old[63])
        self.mark(0, 1, 99)
        new, stats, _ = self.pack("--arena-pages", "1", "--extend-layout",
                                  str(self.last_pack))
        self.assertEqual(new[1], new[63])
        self.assertEqual(new[1], 63*64)
        self.assertEqual(stats["moved_rows"], 2)
        self.assertEqual(stats["stored_granules"], 64)

    def test_extend_layout_cannot_overcommit(self):
        for p in range(64):
            self.mark(p, 0, p+1)
        self.pack("--arena-pages", "1")
        self.mark(0, 1, 99)
        self.pack("--arena-pages", "1", "--extend-layout", str(self.last_pack),
                  error="no room")

    def test_move_budget_preserves_boot_and_skips_occupied_singletons(self):
        self.pack("--max-moves", "1", error="requires --extend-layout")
        for page in range(4):
            for g in range(2):
                self.mark(page, g, page*2+g+1)
        self.mark(4, 0, 10)
        old, _, _ = self.pack()
        args = ("--extend-layout", str(self.last_pack), "--max-moves")
        self.mark(1, 2, 13)
        self.mark(1, 4, 14)
        self.pack(*args, "1", error="row budget exceeded")
        self.pack(*args, "-1", error="row budget")
        new, stats, _ = self.pack(*args, "2")
        self.assertEqual(stats["moved_rows"], 2)
        self.assertEqual(new[:2], old[:2])
        self.assertEqual(new[4], old[4])
        self.assertEqual(new[2:4], [9*64, 11*64])

    def test_growing_singleton_can_move_without_displacing_boot(self):
        self.mark(0, 0, 1)
        self.mark(0, 1, 2)
        self.mark(1, 2, 3)
        old, _, _ = self.pack()
        args = ("--extend-layout", str(self.last_pack), "--max-moves")
        self.mark(1, 1, 4)
        self.pack(*args, "0", error="row budget exceeded")
        new, stats, _ = self.pack(*args, "1")
        self.assertEqual(new[0], old[0])
        self.assertNotEqual(new[1], old[1])
        self.assertEqual(stats["moved_rows"], 1)

    def test_move_budget_counts_displaced_aliases(self):
        self.mark(0, 0, 1)
        self.mark(1, 0, 2)
        self.mark(2, 0, 2)
        old, _, _ = self.pack("--share-identical")
        args = ("--extend-layout", str(self.last_pack), "--max-moves")
        self.mark(0, 1, 3)
        self.pack(*args, "1", error="row budget exceeded")
        new, stats, _ = self.pack(*args, "2")
        self.assertEqual(new[0], old[0])
        self.assertEqual(new[1], new[2])
        self.assertEqual(stats["moved_rows"], 2)

    def test_invalid_inputs(self):
        self.pack("--granule", "63", error="granules")
        self.pack("--arena-pages", "1025", error="arena")
        self.bits.pop()
        self.pack("--share-identical", error="census")
        self.program.pop()
        self.pack("--share-identical", error="program")


if __name__ == "__main__":
    unittest.main()
