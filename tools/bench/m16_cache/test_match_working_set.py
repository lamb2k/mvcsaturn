import unittest

from match_working_set import packed_support, rebalance, restore_groups, working_set
from sparse_replay import bank
from stage_transfer import COMBINED, WORKING_SET, results


class WorkingSetTest(unittest.TestCase):
    def test_support_counts_inputs_and_both_sides_of_indirect_crossings(self):
        tables = [[1, 2], [3]]
        # Repeated samples and fills still count only once per history.
        histories = [({}, [(127, 2), (191, 2)], [(191, 2), (256, 1)], {}),
                     ({}, [(256, 1)], [], {})]
        fallback, stats = packed_support(tables, {1, 2, 3, 4}, histories)
        self.assertEqual(fallback, {(191, 2), (256, 1)})
        self.assertEqual(stats, dict(ranges=3, packed_ranges=2, keys_by_history_count={0: 1, 1: 2, 2: 1},
                                     touched_by_history_count={1: 3, 2: 1}, no_packed_range=[1]))
        with self.assertRaisesRegex(ValueError, "Uncovered"):
            packed_support(tables, {3, 4}, histories)
        with self.assertRaisesRegex(ValueError, "Bad match read"):
            packed_support(tables, {2, 3, 4}, [({}, [], [(191, 65)], {})])

    def test_exchange_preserves_original_and_crossing_keys(self):
        data = bytes([1])*2048+bytes(2048)
        def pack(raw):
            return raw if any(raw) else b"x"
        keys = set(range(26))
        history = [(keys, [(63, 2)], [(64, 1)]*3+[(192, 1)], {})]
        stage, selected, stats = rebalance(data, [[31, 32]], {31}, keys, history, pack, 1)
        self.assertEqual(stage, [3, 31])
        self.assertEqual(selected, (keys-{3}) | {32})
        self.assertEqual((stats["before"], stats["after"], stats["swaps"]), (2084, 2032, 1))
        for resident, observed in [({31, 32}, history),
                                   ({31}, [(keys, [(2047, 2)], [], {})])]:
            with self.assertRaisesRegex(ValueError, "No fit"):
                rebalance(data, [[31, 32]], resident, keys, observed, pack, 1)

    def test_no_swap_if_different_page_or_already_fits(self):
        data = bytes(12288)
        keys = set(range(26))
        with self.assertRaisesRegex(ValueError, "No fit"):
            rebalance(data, [[64]], set(), keys, [], lambda b: b, 1)
        stage, selected, report = rebalance(data, [[64]], set(), keys, [], lambda b: b, 2)
        self.assertEqual((stage, selected, report["swaps"]), ([64], keys, 0))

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
        for other in ("base", "recurring", "follow", "combined"):
            with self.assertRaises(ValueError):
                results(raw, 1, 3, layout=other)

    def test_combined_requires_all_three_new_ranges(self):
        def check(parts):
            raw = b"".join(f"{i} S read ROMG.BIN {a} {n} {2048*n} same ".encode()+s+b"\n"
                           for i, (a, n, s) in enumerate(parts, 1))
            return results(raw, 1, 3, layout="combined")
        self.assertEqual(check(COMBINED), [1, 2, 3])
        for i, old in enumerate(WORKING_SET):
            with self.assertRaisesRegex(ValueError, "Wrong delivery"):
                check(COMBINED[:i]+(old,)+COMBINED[i+1:])
