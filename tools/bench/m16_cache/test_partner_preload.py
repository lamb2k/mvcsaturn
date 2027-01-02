import hashlib
import unittest
from unittest.mock import patch

from matchup_budget import catalog_budget, shared_only
from partner_preload import PADS, bridge, catalog, check_origin, cold, profile, supplement


class PartnerTest(unittest.TestCase):
    def test_reject_reordered_or_mislabeled_input(self):
        rows = [["0"]*9+[value] for value in ("2", "7", "4")]
        with patch.dict(PADS, {1: hashlib.sha256(b"2 7 4").hexdigest()}):
            check_origin(rows, 1)
            with self.assertRaises(ValueError):
                check_origin(rows[::-1], 1)
            with self.assertRaises(ValueError):
                check_origin(rows, 2)

    def test_bridge_preserves_capacity_and_page_limits(self):
        keys = {9, 12, 15, 63, 65, 135}
        lengths = {6, 7, 8, 9}
        # A gap between nearby keys cannot introduce another page. A
        # starting set that already exceeds the cap cannot grow either.
        got = bridge(keys, set(), {13, 14}, lengths, {0, 2}, 2)
        self.assertEqual(got, keys)
        got = bridge(keys, set(), {13, 14}, lengths, {0, 2}, 3)
        self.assertEqual(got, keys | {64, 13, 14})
        self.assertEqual(bridge(keys, {64}, set(), {6, 7}, {0, 2}, 3), keys)
        self.assertEqual(bridge({0x54ff, 0x5501}, set(), set(), {2, 3}, set(), 3),
                         {0x54ff, 0x5501})

    def test_catalog_combination_counts(self):
        tables = {k: [k, k+100] for k in range(64)}
        lengths = dict.fromkeys(tables, 256)
        rows = catalog_budget(tables, lengths)
        self.assertEqual(sum(r["sets"] for r in rows.values()), 73150)
        self.assertEqual([rows[i]["fits"] for i in range(5)],
                         [23800, 34000, 13600, 1700, 50])
        partial, _ = shared_only(tables)
        self.assertFalse(partial[36])
        self.assertEqual(tables[36], [36, 136])

    def test_profile_falls_back_when_stage_is_absent(self):
        tables = {63: [2, 3], 2: [6], 4: [7], 6: [8], 8: [9], 48: [2, 3]}
        lengths = dict.fromkeys(tables, 1024)
        lengths[48] = 278528
        result = profile(tables, lengths, [2, 4, 6, 8], 0, set())
        self.assertEqual(result["skipped"], [48])
        self.assertIsNone(result["selected"])
        with self.assertRaises(ValueError):
            catalog(bytes(2048))

    def test_oversized_page_listing_only_maps_existing_pages_at_limit(self):
        tables = {63: [64*i for i in range(321)], 2: [1, 321*64], 48: [3]}
        result = cold(tables, {63: 22000, 2: 256, 48: 128}, [2]*4, 0)
        self.assertEqual(result["pages"], 320)
        self.assertEqual(result["missing_by_entry"], {63: 1, 2: 1, 48: 0})

    def test_common_then_both_leads_before_skipping_partner(self):
        tables = {63: [0], 2: [1], 4: [2, 3], 6: [4], 8: [5], 48: [6]}
        lengths = dict.fromkeys(tables, 1024)
        lengths[4] = 277000
        row = cold(tables, lengths, [2, 4, 6, 8], 0)
        self.assertEqual(row["loaded"], [63, 2, 6, 8, 48])
        self.assertEqual(row["skipped"], [4])
        self.assertEqual(row["missing_by_entry"][4], 2)
        self.assertEqual(row["mapped"], 5)
        self.assertEqual(row["union_keys"], 7)
        self.assertEqual(row["union_bytes"], 512)
        self.assertEqual(cold(tables, lengths, [2, 8, 2, 8], 0)["used"], 4096)
        with self.assertRaises(ValueError):
            cold(tables, lengths, [0, 2, 6, 8], 0)

    def test_page_limit_and_complete_runs(self):
        # The pair [2, 3] can be retired together. The run [6, 7] cannot.
        tables = [[2, 3, 6], [2, 3, 6, 7]]
        pairs = {36: ([18, 19], [18]), 40: ([9, 11, 22, 70], [9, 11, 70])}
        who, keys, _ = supplement(tables, pairs, {11}, 2)
        self.assertEqual((who, keys), (40, [6, 7, 9, 70]))
        who, keys, _ = supplement(tables, pairs, {11}, 1)
        self.assertIsNone(who)
        self.assertEqual(keys, tables[-1])

    def test_reject_title_piece(self):
        with self.assertRaises(ValueError):
            supplement([[1], [1]], {36: ([0x5500], [0x5500])}, set(), 295)
