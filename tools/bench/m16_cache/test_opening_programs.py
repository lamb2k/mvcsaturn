import unittest
from unittest.mock import patch

from opening_programs import Request, audit, requests, train


def record(field, kind, exit_flag, group=2, saved=False):
    words = [field, 1, kind, exit_flag, group, 41480192, 0, 0] + [0]*8
    words.extend(["", "", "", f"{group}:681:3:22:41402368 " if saved else ""])
    return ("\t".join(map(str, words))+"\n").encode()


def load(field, group=2):
    return (record(field, "group", 0, group) + record(field, "load", 0, group)
            + record(field, "load", 1, group))


class OpeningPrograms(unittest.TestCase):
    table = {30: (2, 5)}
    media = b"52 S read OVL.BIN 30 5 10240 same 1234\n"
    first = Request(50, 53, 1, 2, 41480192, "disc", (681, 3, 41402368))
    later = Request(64, 65, 10, 2, 41480192, "resident", (681, 3, 41402368))

    def test_nested_after_load(self):
        raw = (load(50) + record(53, "group", 0, 3) + record(54, "group", 1, 3, True)
               + record(55, "group", 1))
        rows = requests(raw, self.media, self.table)
        self.assertEqual([(r.group, r.source) for r in rows], [(2, "disc"), (3, "resident")])

    def test_matching_read_required(self):
        raw = load(50) + record(53, "group", 1, saved=True)
        self.assertEqual(requests(raw, self.media, self.table), [self.first])
        for media in (b"", self.media*2, self.media.replace(b"same", b"bad"),
                      self.media.replace(b"52", b"54"), self.media.replace(b"52", b"49")):
            with self.assertRaises(ValueError):
                requests(raw, media, self.table)
        with self.assertRaises(ValueError):
            requests(raw, self.media, {30: (4, 5)})
        with self.assertRaises(ValueError):
            requests(load(50), self.media, self.table)
        with self.assertRaises(ValueError):
            requests(record(50, "group", 0)+record(51, "group", 1), b"", self.table)

    @patch("opening_programs.directory")
    @patch("opening_programs.profile")
    def test_training_intersection(self, profile, directory):
        runs = [(i, [], {2, i+10}) for i in range(3)]
        profile.side_effect = runs
        ovl = bytes(30)+b"\x21\xb8"
        self.assertEqual(train(range(3), ovl), dict(groups=[2], sizes={2: 8632}, pages=3))
        profile.side_effect = runs
        with self.assertRaises(ValueError):
            train(range(3), ovl, only=10)
        profile.side_effect = [runs[0]]*3
        with self.assertRaises(ValueError):
            train(range(3), ovl)

    @patch("opening_programs.profile")
    def test_only_planned_bypass(self, profile):
        def compare(a, b, marker=b"53 1 2 2680144 0\n"):
            profile.side_effect = [
                (1, [Request(50, 53, 1, 2, 41480192, "disc", ()), a], set()),
                (1, [self.first, b], set())]
            return audit(None, lambda name: marker, self.table, [2])

        second = Request(64, 67, 10, 2, 41480192, "disc", ())
        self.assertEqual(compare(second, self.later)["restored"], [(9, 2)])
        with self.assertRaises(ValueError):
            compare(second, Request(64, 65, 10, 2, 41480192, "resident", (685, 3, 41418752)))
        with self.assertRaises(ValueError):
            compare(self.later, second)
        with self.assertRaises(ValueError):
            compare(second, self.later, b"54 1 2 2680144 0\n")
        with self.assertRaises(ValueError):
            compare(second, self.later, b"")
        with self.assertRaises(ValueError):
            compare(second, Request(64, 65, 10, 3, 41480192, "resident", (681, 3, 41402368)))
