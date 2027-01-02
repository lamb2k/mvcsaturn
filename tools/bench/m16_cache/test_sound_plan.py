import struct
import unittest

from sound_plan import batches, footprint, metadata, plan, verify_trial


def fixture():
    start = 9422
    base = start + 647*10
    order = base + 18*16
    mapping = order + 2*647
    raw = bytearray(mapping + 64)
    struct.pack_into(">4s7H", raw, 0, b"MVA4", 0, 647, 0, 18, 647, 0, start)
    struct.pack_into(">H", raw, 24, len(raw))
    raw[mapping:] = bytes([255])*64
    for i in range(18):
        raw[mapping+2*i] = i
        first = 36*i
        count = 36 if i < 17 else 35
        struct.pack_into(">8sHHI", raw, base+16*i, f"SND{2*i:02}   ".encode(),
                         first, count, 100*count)
        for k in range(count):
            struct.pack_into(">IHHH", raw, start+10*(first+k), (i<<24) + 100*k, 99, 0, 10)
            struct.pack_into(">H", raw, order+2*(first+k), first+k)
    return raw


class SoundPlanTest(unittest.TestCase):
    def test_effect_set_charges_each_clip_once(self):
        meta = metadata(fixture())
        self.assertEqual(footprint(meta, [0, 2, 2, 37]),
                         dict(distinct=3, packed_bytes=300, prefix_bytes=500,
                              excess_with_reserve=0, excess_without_reserve=0))
        meta[0][:7] = [(0, i*64000, 64000, 1) for i in range(7)]
        result = footprint(meta, range(7))
        self.assertEqual(result["excess_with_reserve"], 58912)
        self.assertEqual(result["excess_without_reserve"], 22048)
        for ids in ([], [-1], [647]):
            with self.assertRaises(ValueError):
                footprint(meta, ids)

    def test_service_batches_and_verified_reads(self):
        prefixes = {0: 200, 9: 17000, 3: 2048, 6: 2048, 1: 3000}
        events = (b"6810 0 0 2 2\n6840 1 1 2 8\n6870 1 2 2 8\n"
                  b"6900 1 3 2 8\n6930 1 4 2 8\n6970 2 5 2 8\n")
        reads = (b"6830 S read SND18.BIN 0 2 4096 same a\n"
                 b"6860 S read SND18.BIN 2 7 14336 same a\n"
                 b"6890 S read SND06.BIN 0 1 2048 same a\n"
                 b"6920 S read SND12.BIN 0 1 2048 same a\n"
                 b"6960 S read SND02.BIN 0 2 4096 same a\n")
        self.assertEqual(batches(prefixes, events, reads), dict(reads=5, sectors=13))
        for bad in (reads+reads, reads.replace(b"same", b"bad"), reads.replace(b"6830", b"6800"),
                    reads.replace(b"2 7 14336", b"2 8 16384")):
            with self.assertRaises(ValueError):
                batches(prefixes, events, bad)
        for bad in (events.replace(b"2 8", b"2 7"), events.rsplit(b"6970", 1)[0],
                    events.replace(b"0 0 2 2", b"0 0 2 8"), events.replace(b"6840 1", b"6840 0"),
                    events.replace(b"6970", b"6950"), events.replace(b"2 5 2", b"2 4 2")):
            with self.assertRaises(ValueError):
                batches(prefixes, bad, reads)

    def test_check_address_and_hint_log(self):
        meta = metadata(fixture())
        # Simulate clip 623 at offset 20 of a planned file.
        meta[0][623] = (6, 20, 100, 1)
        logs = {"aliases96.tsv": (f"6803 0 15 {0x25a7c442} {0x4d564134} 2\n2 0\n"
                                 "36 12 1791\n38 6 1023\n40 2 511\n").encode(),
                "voices.tsv": b"K 8100 401 0 623 0 0 0 152\n"}
        result = dict(roster=[18, 36, 38, 40], ring_base=4608, observed_ring_bases=[4608],
                      prefixes={0: 100, 6: 200})
        self.assertEqual(verify_trial(meta, logs.__getitem__, result, 6942),
                         dict(address=152, starts=1))
        with self.assertRaises(ValueError):
            verify_trial(meta, logs.__getitem__, result, 6999)
        logs["voices.tsv"] = logs["voices.tsv"].replace(b"152", b"150")
        with self.assertRaises(ValueError):
            verify_trial(meta, logs.__getitem__, result, 6942)

    def test_aliases_preserve_order_and_respect_existing_mapping(self):
        raw = fixture()
        before = bytes(raw)
        roster = [18, 36, 38, 40]
        _, old = plan(metadata(raw), roster)
        _, new = plan(metadata(raw), roster, True)
        self.assertEqual(list(old["prefixes"]), [0, 9])
        self.assertEqual(list(new["prefixes"]), [0, 9, 3, 6, 1])
        self.assertEqual(raw, before)
        raw[-64+36] = 9
        _, new = plan(metadata(raw), roster, True)
        self.assertEqual(list(new["prefixes"]), [0, 9, 3, 1])

    def test_density_and_rounding(self):
        raw = fixture()
        struct.pack_into(">H", raw, 9422+8, 65535)
        struct.pack_into(">H", raw, 9422+36*10+8, 11)
        chosen, row = plan(metadata(raw), [2]*4, True, budget=101)
        self.assertEqual(chosen, {0, 36})
        self.assertEqual(row["charged"], 100)
        self.assertEqual(row["prefixes"], {0: 100, 1: 100})
        self.assertEqual(row["ring_base"], 4608)

    def test_untrusted_metadata(self):
        raw = fixture()
        for offset in (0, 9422, 9422+6470, 9422+6470+288, len(raw)-64):
            bad = raw.copy()
            bad[offset] = 254
            with self.assertRaises(ValueError):
                metadata(bad)
        with self.assertRaises(ValueError):
            metadata(raw[:-1])
        with self.assertRaises(ValueError):
            plan(metadata(raw), [99]*4)
