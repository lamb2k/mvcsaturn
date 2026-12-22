import unittest

from irq_events import INPUT_BYTES
from pad_delivery import mapped_pair
from selection_clock import Edge, opening


class SelectionClockTest(unittest.TestCase):
    def setUp(self):
        counts = (1749, 1750, 1752, 1752, 1753, 1754, 1755)
        self.fields = [(f, g, 4, 0, 0, 0, 0, 0) for f, g in enumerate(counts, 99)]
        self.pads = [(100, 1750, 0xffb8), (101, 1752, 0xffb8),
                     (103, 1753, 0xfff8), (104, 1754, 0xfff8)]
        self.calls, self.published, self.reads = {}, {}, []
        for g, field in enumerate((100, 100, 102, 103, 104), 1750):
            raw = 0xffffffbf if g in (1752, 1753) else 0xffffffff
            ports = mapped_pair(raw)
            self.calls[g] = dict(store=(field, 225, raw))
            self.published[g] = (field, raw, *ports)
            for offset in INPUT_BYTES:
                shift = 0 if offset & 1 else 8
                self.reads.append((g, offset, ports[offset >> 4] >> shift & 255))

    def check(self):
        return opening(self.fields, self.pads, self.calls, self.published,
                       self.reads, last=1754)

    def test_skipped_counter_still_read(self):
        missed, edges = self.check()
        self.assertEqual(missed, [1751])
        self.assertEqual(edges, [Edge(1, 100, 1750, 0xffb8, 102, 1752),
                                 Edge(3, 103, 1753, 0xfff8, 104, 1754)])

    def test_missing_field(self):
        del self.fields[3]
        self.assertRaisesRegex(ValueError, "broken field", self.check)

    def test_invented_request(self):
        self.pads.insert(1, (100, 1751, 0xffb8))
        self.assertRaisesRegex(ValueError, "wrong bot", self.check)

    def test_missing_read_at_skipped_counter(self):
        del self.reads[len(INPUT_BYTES)]
        self.assertRaisesRegex(ValueError, "wrong input byte", self.check)

    def test_missing_store(self):
        self.calls[1751]["store"] = None
        self.assertRaisesRegex(ValueError, "unmatched queue", self.check)

    def test_unobserved_button(self):
        self.pads[0] = (100, 1750, 0x7ff8)
        self.assertRaisesRegex(ValueError, "wrong delivery", self.check)

    def test_ahead_of_game(self):
        self.published[1751] = (101, *self.published[1751][1:])
        self.assertRaisesRegex(ValueError, "ahead of publications", self.check)

    def test_premature_ending(self):
        self.fields[5] = (104, 1755, *self.fields[5][2:])
        self.assertRaisesRegex(ValueError, "before final publication", self.check)
