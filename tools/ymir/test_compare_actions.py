import unittest

from compare_actions import align, compare, SETUP, GROUPS


def sample(values, start=65534):
    ticks = [dict(field=i, gf=(start+i) % 65536) for i in range(len(values))]
    rows = [dict.fromkeys(SETUP + GROUPS["inputs"] + GROUPS["actors"], 0)
            for _ in ticks]
    for row, tick, value in zip(rows, ticks, values):
        row.update(tick, p1=value)
    return ticks, rows


class CompareTest(unittest.TestCase):
    def test_picture_prefix_stops_at_first_unequal_change(self):
        from compare_actions import picture_prefix
        def rows(values):
            return [dict(field=i+8, spriteHash=v) for i, v in enumerate(values)]
        a = rows([4, 4, 5, 6, 7])
        b = rows([4, 5, 5, 9, 7])
        self.assertEqual(picture_prefix(a, b, 8, 12, "spriteHash"),
                         dict(matched=[(2, 1)], different=[(3, 6), (3, 9)], remaining=None))
        self.assertEqual(picture_prefix(a, b, 8, 9, "spriteHash"),
                         dict(matched=[], different=None, remaining=[0, 1]))
        self.assertEqual(picture_prefix(a, a, 8, 12, "spriteHash")["matched"],
                         [(2, 2), (3, 3), (4, 4)])
        for bad in (b[:-1], [b[0]] + b, list(reversed(b)), rows([3, 4, 5, 6, 7])):
            with self.assertRaises(ValueError):
                picture_prefix(a, bad, 8, 12, "spriteHash")
        with self.assertRaises(ValueError):
            picture_prefix(a, b, 8, 12, "pixels")

    def test_wrap_and_shared_end(self):
        a = align(*sample([0, 0, 1, 2]))
        b = align(*sample([0, 1, 1]))
        r = compare(a, b)
        self.assertEqual(r["shared_gf_delta"], 2)
        self.assertIsNone(r["inputs"]["first_order_difference"])
        self.assertFalse(r["inputs"]["same_timed_runs"])
        self.assertEqual([item[0] for item in r["inputs"]["first_difference"]], [2, 1])
        self.assertTrue(r["actors"]["same_timed_runs"])

    def test_trailing_transition(self):
        a = align(*sample([0, 1, 1]))
        b = align(*sample([0, 1, 0]))
        self.assertEqual(compare(a, b)["inputs"]["first_order_difference"], 2)
        b[0][1]["stage"] = 2
        with self.assertRaises(ValueError):
            compare(a, b)

    def test_missing_duplicate_or_wrong_counter(self):
        ticks, rows = sample([0, 1, 2])
        for bad in (rows[:-1], rows + rows[-1:], rows[1:], [dict(rows[0], gf=3)] + rows[1:]):
            with self.assertRaises(ValueError):
                align(ticks, bad)

    def test_actor_transition_during_repeated_counter(self):
        ticks, rows = sample([0, 0, 0])
        ticks[1]["gf"] = rows[1]["gf"] = ticks[0]["gf"]
        a = align(ticks, rows)
        rows[1]["actor2"] = 12
        b = align(ticks, rows)
        result = compare(a, b)
        self.assertEqual(result["actors"]["first_order_difference"], 1)
        self.assertTrue(result["inputs"]["same_timed_runs"])

    def test_field_gaps_unwrapped_counter(self):
        ticks, rows = sample([0, 1, 2])
        ticks[-1]["gf"] = 65536
        self.assertEqual(align(ticks, rows)[-1][0], 2)

class DemandPrefix(unittest.TestCase):
    def paths(self, reserved=False):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        a, b = [Path(temp.name) / key for key in ("control", "trial")]
        for p in (a, b):
            p.mkdir()
            top = 192 if reserved and p == b else 128
            (p / "timed.tsv").write_text(f"field top tick\n3 128 10\n4 {top} 11\n5 {top} 12\n")
            for name in ("clock.tsv", "actions.tsv"):
                (p / name).write_text("field\tgf\n3\t10\n4\t11\n5\t12\n")
        return a, b

    def test_only_accept_declared_reservation(self):
        from compare_actions import demand_prefix
        a, b = self.paths(True)
        with self.assertRaises(ValueError):
            demand_prefix(a, b, 5)
        self.assertEqual(demand_prefix(a, b, 5, top_change=(4, 128, 192))["timed.tsv"], 2)
        for change in [(4, 128, 256), (3, 128, 192), (5, 128, 192)]:
            with self.assertRaises(ValueError):
                demand_prefix(a, b, 5, top_change=change)
        p = b / "timed.tsv"
        p.write_text(p.read_text().replace("192 11", "192 12"))
        with self.assertRaises(ValueError):
            demand_prefix(a, b, 5, top_change=(4, 128, 192))

    def test_require_complete_matching_input_and_clock(self):
        from compare_actions import demand_prefix
        for name in ("actions.tsv", "clock.tsv"):
            a, b = self.paths()
            p = b / name
            p.write_text("field\tgf\n3\t10\n4\t12\n5\t12\n")
            with self.assertRaises(ValueError):
                demand_prefix(a, b, 5)
            for path in (a, b):
                (path / name).write_text("field\tgf\n4\t11\n5\t12\n")
            with self.assertRaises(ValueError):
                demand_prefix(a, b, 5)
