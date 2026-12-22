import struct
import unittest

from overlay_layout import check_transfers, classic_title_split, fighter_fit, fixed_region, window_pages


class OverlayLayout(unittest.TestCase):
    def test_fighter_fit(self):
        groups = [dict(type="char", kind=0, need=n) for n in (64, 64, 48, 32, 16)]
        groups += [dict(type="mode", kind=0, need=96), dict(type="tail", kind=1, need=96)]
        slots, _ = fixed_region(0, 256, [32, 64, 48, 64])
        self.assertEqual(fighter_fit(groups, slots), (5, 0, None))
        # More slots and bytes, but only one region can hold a large fighter.
        split, _ = fixed_region(0, 256, [48, 80, 48, 32, 16])
        split.append((128, 512, 1))
        self.assertEqual(fighter_fit(groups, split), (5, 3, (0, 1, 2, 3)))
        self.assertEqual(fighter_fit(groups, slots[:3]), (5, 5, (0, 1, 2, 3)))
        self.assertEqual(fighter_fit(groups[:3], slots), (0, 0, None))

    def test_title_split(self):
        region, _ = fixed_region(0x22c1e0, 0x259000,
                                 [53248, 43792, 42992, 40544], [0, 0, 1024])

        def layout(sizes):
            slots = region.copy()
            base = 0x2787000
            for size in sizes:
                slots.append((size * 1024, base, 1))
                base += size * 1024
            return slots

        slots = layout([16] * 3 + [10] + [16] * 4 + [6])
        groups = [dict(need=12288, kind=1) for _ in range(240)]
        for group in (20, 21):
            groups[group]["kind"] = 0
        groups[67]["need"] = 8192
        self.assertTrue(classic_title_split(slots, groups))
        for wrong in (layout([16] * 8), layout([6, 10] + [16] * 7),
                      layout([16] * 3 + [10] + [16] * 4 + [8])):
            self.assertFalse(classic_title_split(wrong, groups))
        self.assertFalse(classic_title_split(slots, groups[:-1]))
        for index in (3, 9, 12):
            wrong = slots.copy()
            cap, base, kind = wrong[index]
            wrong[index] = (cap, base - 1024, kind)
            self.assertFalse(classic_title_split(wrong, groups))
        for index, need in ((67, 6144), (67, 10256), (239, 4096),
                            (21, 43008), (69, 16400), (20, 0)):
            wrong = groups.copy()
            wrong[index] = dict(groups[index], need=need)
            self.assertFalse(classic_title_split(slots, wrong))
        groups[69]["kind"] = 0
        self.assertFalse(classic_title_split(slots, groups))

    def test_window_pages(self):
        self.assertEqual(window_pages([16]*8), 32)
        self.assertEqual(window_pages([16, 10]), 7)
        with self.assertRaises(ValueError):
            window_pages([0, 16])

    def test_region(self):
        caps = [53248, 43792, 42992, 40544]
        slots, end = fixed_region(2277856, 0x259000, caps)
        self.assertEqual([s[0] for s in slots], caps)
        self.assertEqual(end, 2277856 + sum(caps))
        padded, top = fixed_region(2277856, 0x259000, caps, [0, 0, 1024])
        self.assertEqual(padded[:3], slots[:3])
        self.assertEqual(padded[3][1], slots[3][1] + 1024)
        self.assertEqual(top, end + 1024)
        for invalid in ([0, 0], [0, 0, -16], [0, 0, 15], [0, 0, 4096]):
            with self.assertRaises(ValueError):
                fixed_region(2277856, 0x259000, caps, invalid)
        with self.assertRaises(ValueError):
            fixed_region(2277856, end-1, caps)

    def test_partial_sector(self):
        image = struct.pack(">4sIII", b"OVLE", 1, 2, 42036).ljust(4096+43008, b"\0")
        groups = [dict(kind=0, need=42992)]
        with self.assertRaisesRegex(ValueError, "16 bytes"):
            check_transfers(image, groups, [(42992, 0, 0), (4096, 42992, 0)], 50000)
        check_transfers(image, groups, [(42992, 0, 0), (4096, 43008, 0)], 50000)
        with self.assertRaisesRegex(ValueError, "extent"):
            check_transfers(image[:-1], groups, [(42992, 0, 0)], 50000)

    def test_cart(self):
        image = struct.pack(">4sIII", b"OVLE", 1, 2, 10644).ljust(16384, b"\0")
        groups = [dict(kind=1, need=10992)]
        with self.assertRaisesRegex(ValueError, "no eligible"):
            check_transfers(image, groups, [(10240, 0, 1)], 50000)
        with self.assertRaisesRegex(ValueError, "256 bytes"):
            check_transfers(image, groups, [(12032, 0, 1)], 50000)
        check_transfers(image, groups, [(10240, 0, 1), (16384, 10240, 1)], 50000)
