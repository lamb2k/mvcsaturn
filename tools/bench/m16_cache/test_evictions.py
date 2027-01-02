"""Synthetic eviction audit. Units are 256 bytes and each page has 16."""
import struct
import unittest

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, PUT, RECORD
from evictions import audit, entries, outside, ownership, stats, unclaimed


def event(i, key, before, after=None, caller=RAW_PUT, length=2048):
    result = bytearray()
    put = after is not None
    for ret in (False, True):
        row = bytearray(RECORD)
        arg = key + 1 | 0xf000 if put else key
        struct.pack_into(">10I", row, 0, i, i, i, 0 if ret else (PUT if put else LOAD),
                         arg, 0, length, 0, 0, caller)
        tags = after if ret and put else before
        for j, (k, start) in enumerate(tags.items()):
            struct.pack_into(">HH", row, 40 + 8 * j, 0xf000 | (k + 1), start)
        struct.pack_into(">I", row, 1324, int(put and ret))
        result.extend(row)
    return result


class Evictions(unittest.TestCase):
    def test_full_directory(self):
        old = {i: (i, i + 1) for i in range(160)}
        new = {i: span for i, span in old.items() if i != 159}
        new[200] = (176, 184)
        self.assertEqual(outside(old, new, 200), ({159}, {159}, 0))

    def test_reuse_and_overlap(self):
        first = event(1, 1, {2: 0, 3: 8, 4: 16}, {1: 0})
        overwrite = event(2, 5, {1: 0}, {1: 0, 5: 8})
        later = event(3, 3, {1: 0, 5: 8}) + event(4, 4, {1: 0, 5: 8})
        result = stats(audit(first + overwrite + later, 1, 5)["raw"])
        self.assertEqual(result["removed"], 3)
        self.assertEqual(result["extra"], 2)
        self.assertEqual(result["distinct_later_misses"], 2)
        self.assertEqual(result["no_recorded_conflict"], 1)

    def test_reinstalled_before_request(self):
        data = event(1, 1, {2: 8}, {1: 0})
        data += event(2, 2, {1: 0}, {1: 0, 2: 8}) + event(3, 2, {1: 0, 2: 8})
        self.assertEqual(stats(audit(data, 1, 4)["raw"])["asked_again"], 0)

    def test_multi_sector_request_counted_once(self):
        data = event(1, 1, {2: 8, 3: 16}, {1: 0}) + event(2, 2, {1: 0}, length=4096)
        row = stats(audit(data, 1, 3)["raw"])
        self.assertEqual(row["asked_again"], 2)
        self.assertEqual(row["distinct_later_misses"], 1)
        self.assertEqual(row["no_recorded_conflict"], 0)

    def test_neighbour_first(self):
        data = event(1, 8, {9: 0}) + event(2, 7, {9: 0}, {7: 0}, PACKED_PUT)
        data += event(3, 8, {7: 0}, {7: 0, 8: 8}, PACKED_PUT)
        rows = audit(data, 1, 4)
        self.assertEqual(stats(rows["neighbour"])["worst"], 1)
        self.assertEqual(stats(rows["demand"])["worst"], 0)

    def test_invalid_tags(self):
        with self.assertRaises(ValueError):
            entries(event(1, 1, {2: 9}), 0)
        with self.assertRaises(ValueError):
            outside({1: (0, 8)}, {1: (0, 8), 2: (4, 12)}, 2)

    def test_program_copy_and_pool_owner(self):
        sample = bytearray(2676)
        struct.pack_into(">I", sample, 0, 2)
        struct.pack_into(">H10x3H", sample, 1328, 234, 0x12, 0, 0)
        sample[1968 + 3] = 0xfe
        struct.pack_into(">I", sample, 2672, 256)
        pages = struct.pack(">I", 4) + bytes(2048)
        samples = ownership(sample, pages)
        self.assertTrue(unclaimed(samples, 0, 1, 3))
        for at in (16, 32, 48, 0x3000):
            self.assertFalse(unclaimed(samples, at, 1, 3))
        self.assertTrue(unclaimed(samples, 0x3001, 1, 3))
        self.assertFalse(unclaimed(samples, 0, 3, 4))
        with self.assertRaises(ValueError):
            ownership(sample[:-1], pages)

    def test_claim_before_eviction(self):
        data = event(1, 2, {}, {2: 16}) + event(2, 1, {2: 16}, {1: 0})
        data += event(3, 2, {1: 0})
        clean = [(3, set(), bytes(2), 0)]
        for samples, expected in [(clean, 1), ([(1, {1}, bytes(2), 0)] + clean, 0), ([], 0)]:
            row = stats(audit(data, 2, 4, samples)["raw"])
            self.assertEqual(row["clear_samples"], expected)


if __name__ == "__main__":
    unittest.main()
