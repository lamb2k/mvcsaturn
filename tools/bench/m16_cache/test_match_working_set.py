import unittest

from match_working_set import restore_groups, working_set
from sparse_replay import bank
from stage_transfer import WORKING_SET, results


class WorkingSetTest(unittest.TestCase):
    def test_whole_groups_with_fixed_scratch(self):
        romd = bytes(64*6144)
        full = set(range(41*32))
        chosen = set(range(39*32))
        keys = restore_groups(romd, chosen, full, lambda b: b)
        self.assertTrue(chosen <= keys < full)
        self.assertEqual(len(keys), 40*32)
        self.assertEqual(keys, set(range(40*32)))
        self.assertEqual(restore_groups(romd, chosen, full, lambda b: b"x"), full)

    def test_retain_crossing_and_drop_unused(self):
        tables = [[1, 2, 3], [5, 4]]
        history = [({1, 2, 3, 4, 5, 7}, [(126, 4), (254, 4)], [(190, 4)], {})]
        # 1-2 is adjacent. 3-4 spans tables. 2-3 is an observed fill, but
        # direct now. Only the old reader duplicate of 2 is retained.
        self.assertEqual(working_set(tables, {2, 8}, history), {2, 3, 4, 7})

    def test_duplicate_mapping_changes_adjacency(self):
        history = [({1, 2}, [], [(127, 2)], {})]
        self.assertEqual(working_set([[1, 2], [2]], set(), history), {1, 2})
        self.assertEqual(working_set([[1, 2]], set(), history), set())

    def test_title_reserved(self):
        with self.assertRaises(ValueError):
            working_set([], set(), [({0x5500}, [], [], {})])

    def test_padding_preserves_shared_scratch(self):
        blocks = [(1, 1, b"x"*64)]
        pages, used = bank(blocks, "shared", reserve_pages=21)
        self.assertEqual(len(pages), 23)
        self.assertEqual(pages[0][6:8], b"\x00\x15")
        self.assertEqual(used, bank(blocks, "shared")[1])
        self.assertTrue(all(not any(p) for p in pages[1:]))
        self.assertIs(pages[-2].obj, pages[-3])
        for mode, count in [("shared", 0), ("shared", 31), ("main", 21)]:
            with self.assertRaises(ValueError):
                bank(blocks, mode, reserve_pages=count)

    def test_working_delivery_is_distinct(self):
        raw = b"".join(f"{i} S read ROMG.BIN {a} {n} {2048*n} same ".encode()+s+b"\n"
                       for i, (a, n, s) in enumerate(WORKING_SET, 1))
        self.assertEqual(results(raw, 1, 3, layout="working"), [1, 2, 3])
        for other in ("base", "recurring", "follow"):
            with self.assertRaises(ValueError):
                results(raw, 1, 3, layout=other)
