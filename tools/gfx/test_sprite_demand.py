import unittest

from check_sprite_demand import audit_requests, check, classify_demand, visible


class DemandTest(unittest.TestCase):
    def test_scene_order(self):
        packs = {30: {1: 1, 2: 0}, 41: {1: 7, 2: 3}, 44: {3: 4}, 32: {5: 6}}
        result = classify_demand(range(1, 6), packs, [30, 41])
        self.assertEqual(result[1], ("tile", 41, (41,)))
        self.assertEqual(result[2], ("blank", 30, (41,)))
        self.assertEqual(result[3], ("not_resident", None, (44,)))
        self.assertEqual(result[4], ("no_payload", None, ()))
        self.assertEqual(result[5], ("not_resident", None, (32,)))
        self.assertEqual(classify_demand([2], packs, [41, 30])[2][0], "tile")
        self.assertEqual(classify_demand([1], packs, [])[1][0], "not_resident")
        for order in ([30, 30], [45]):
            with self.assertRaises(ValueError):
                classify_demand([1], packs, order)

    def test_late_and_unobserved(self):
        packs = {30: {2: 0}, 32: {1: 6, 2: 7}}
        rows = [(5, [30], [1, 2, 1, 3]), (5, [30, 32], [1]),
                (9, [32], []), (10, [30], [1])]
        events = list(audit_requests(packs, rows))
        self.assertEqual([e[3] for e in events], [5, 9, 5, None, None, None])
        self.assertEqual([e[2][0] for e in events],
                         ["not_resident", "blank", "not_resident", "no_payload",
                          "tile", "not_resident"])
        for bad in ([], rows[::-1], rows + [(11, [44], [])]):
            with self.assertRaises(ValueError):
                list(audit_requests(packs, bad))

    def test_wrap_flip_crop(self):
        self.assertEqual(list(visible(0x00500010, 0x000f1100)), [15, 0, 31, 16])
        self.assertEqual(list(visible(0x00500010, 0x000f1160)), [16, 31, 0, 15])
        self.assertEqual(list(visible(0x00400010, 0x000f0120)), [15])
        self.assertEqual(list(visible(0x00106000, 0xffff0080)), [0x3ffff])

    def test_skipped_sequence(self):
        hit = ["1 1 1 0 0 0 500010:f0000"]
        skip = ["1 1 1 0 0 0"]
        self.assertTrue(check({15}, hit, hit)["covered"])
        self.assertFalse(check({15}, hit, skip)["covered"])
        self.assertFalse(check({15}, skip, hit)["covered"])
        self.assertFalse(check({15, 16}, hit, hit)["covered"])
        with self.assertRaises(ValueError):
            check(set(), hit, hit)
        with self.assertRaises(ValueError):
            check({15}, hit + hit, hit)


if __name__ == "__main__":
    unittest.main()
