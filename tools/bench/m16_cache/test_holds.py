"""Synthetic cache history and picture boundary tests."""
import struct
import unittest

from clusters import PACKED_PUT
from compare import RECORD
from holds import report
from test_compare import capture
from test_evictions import event


def data():
    log = capture()
    raw = bytearray()
    blocks = []
    # A previous hit is unnecessary for a sector to have been resident.
    tags = {4: 0, 5: 8}
    for index, (key, finish) in enumerate(((2, 100), (4, 116), (5, 128), (2, 140), (6, 141))):
        before = tags
        tags = {key: 0, 5: 8} if key != 5 else {4: 0, 5: 8}
        for n in (0, 1):
            i = 1 + 2 * index + n
            pair = event(i, key, before, tags if n else None, PACKED_PUT)
            for off in (0, RECORD):
                struct.pack_into(">I", pair, off + 4, finish - 1 + n)
            raw.extend(pair)
        blocks.append(f"{finish} S read ROMD.BIN {3840 + 4 * key} 4 8192 same 0")
    log.update({"ranks.bin": bytes(raw), "ldchk.tsv": "\n".join(blocks).encode()})
    return log


class Holds(unittest.TestCase):
    def test_before_and_after_closed_gap(self):
        largest, following = report(data().__getitem__, limit=2)
        self.assertEqual((largest["start"], largest["end"], largest["fields"]), (100, 140, 40))
        self.assertEqual([(r["key"], r["state"], r["repeat"]) for r in largest["reads"]],
                         [(4, "removed", False), (5, "present", False), (2, "removed", True)])
        self.assertEqual(largest["tags"], {"removed": 2, "present": 1})
        self.assertEqual(following["reads"], [])

    def test_bad_loader_or_cache_history(self):
        log = data()
        original = log["ldchk.tsv"]
        for changed in (original.replace(b"same", b"wrong", 1), original.split(b"\n", 1)[1],
                        original.replace(b"116 S", b"110 S"), original + b"\n" + original):
            log["ldchk.tsv"] = changed
            with self.assertRaises(ValueError):
                report(log.__getitem__)
        log = data()
        log["ranks.bin"] = log["ranks.bin"][:-2 * RECORD]
        with self.assertRaises(ValueError):
            report(log.__getitem__)

    def test_unseen_includes_no_earlier_tag(self):
        rows = report(data().__getitem__, limit=200)
        self.assertEqual(sorted(r["end"] for r in rows if r["tags"]["unseen"]), [100, 141])


if __name__ == "__main__":
    unittest.main()
