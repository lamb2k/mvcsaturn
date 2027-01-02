"""Synthetic eviction audit. Units are 256 bytes and each page has 16."""
import struct
import unittest

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, PUT, RECORD
from evictions import audit, entries, nonfull, outside, ownership, raw_tails, stats, unclaimed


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
    def test_one_overlap_and_twelve_unrelated_removals(self):
        before = {k: k*8 for k in range(55)}
        after = {k: k*8 for k in range(13, 55)}
        after[100] = 0
        data = event(1, 100, before, after) + event(2, 6, after)
        rows = audit(data, 1, 3, [(2, {3}, bytes(4), 0)])["raw"]
        result = nonfull(rows)["combined"]
        self.assertEqual(result["extra"], 12)
        self.assertEqual(result["worst"], 13)
        self.assertEqual(result["worst_example"]["later_requests"],
                         [dict(sector=6, step=1, field=2, previous=(48, 56),
                               samples=1, program_samples=1, owner_samples=0)])
        self.assertEqual(result["worst_example"]["destination"], (0, 8))
        self.assertEqual(result["clear_samples"], 0)

    def test_tag_pressure_requires_new_key_and_full_directory(self):
        full = {k: k * 8 for k in range(160)}
        # A new key reuses one span and also drops an unrelated tag.
        fewer = {k: start for k, start in full.items() if k not in (0, 159)}
        fewer[200] = 0
        data = event(1, 200, full, fewer) + event(2, 159, fewer)
        # Free space elsewhere still needs a directory slot.
        separate = dict(full)
        del separate[159]
        separate[200] = 1280
        other = event(1, 200, full, separate) + event(2, 310, separate)
        refresh = event(1, 0, full, full) + event(2, 310, full)
        rows = audit(data, 1, 3)["raw"] + audit(other, 1, 3)["raw"] + audit(refresh, 1, 3)["raw"]
        self.assertEqual(nonfull(rows)["combined"]["writes"], 0)
        self.assertEqual(stats(rows)["directory"], dict(
            peak_before=160, full_new=2, full_no_overlap=1, full_overlap=1,
            full_overlap_with_extra=1, full_overlap_later_misses=1))
        self.assertEqual(stats([])["directory"]["peak_before"], 0)

    def test_tail_reuse_and_peak(self):
        def row(i, key, before, after=None):
            data = event(i, key, before, after)
            for off in (0, RECORD):
                if after is not None:
                    struct.pack_into(">II", data, off + 16, 0x8000 | (key + 1), 0x202EF4F8)
                tags = after if off and after is not None else before
                for j, k in enumerate(tags):
                    struct.pack_into(">H", data, off + 40 + j * 8, 0x8000 | (k + 1))
            if after is None:
                struct.pack_into(">I", data, RECORD + 32, 1)
            return data

        data = row(1, 2, {}, {2: 0}) + row(2, 5, {2: 0}, {5: 0})
        data += row(3, 5, {5: 0}) + row(4, 8, {5: 0}, {8: 0})
        self.assertEqual(raw_tails(data, 2, 4), dict(
            writes=1, short_writes=1, distinct=1, removed=1, full_at_write=0,
            peak_tags=1, peak_tails=1, peak_bytes_omitted=1792, requests=1, hits=1))
        self.assertEqual(raw_tails(data, 1, 5)["peak_bytes_omitted"], 1792)
        self.assertEqual(raw_tails(data, 3, 4)["hits"], 1)
        # A raw write from an unrelated source does not qualify.
        self.assertEqual(raw_tails(event(1, 2, {}, {2: 0}), 1, 2)["writes"], 0)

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
