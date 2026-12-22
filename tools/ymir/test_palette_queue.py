import unittest

from palette_queue import ABANDON, COMMIT, PLOT, PUBLISH, RECORD, WRITE, Ring, replay


class PaletteQueueTest(unittest.TestCase):
    def test_all_bank_lengths_and_wrap(self):
        ring = Ring(23)
        for count in range(1, 17):
            for start in (0, 2048-count):
                for colors in ([0xffff]*count, range(count), [x//3 for x in range(count)]):
                    writes = list(enumerate(colors, start))
                    for pair in writes:
                        ring.put(*pair)
                    end = ring.seal()
                    self.assertEqual(ring.read(end), writes)
                    ring.tail = end

    def test_partial_wrap_pending_and_same_index(self):
        ring = Ring(7)
        ring.put(14, 7)
        ring.put(15, 7)
        first = ring.seal()
        ring.put(16, 7)
        ring.put(16, 3)
        self.assertEqual(ring.read(first), [(14, 7), (15, 7)])
        ring.tail = first
        ring.put(17, 8)
        ring.put(19, 9)
        self.assertEqual(ring.read(ring.seal()), [(16, 7), (16, 3), (17, 8), (19, 9)])

    def test_overflow_does_not_corrupt_pending_record(self):
        ring = Ring(4)
        ring.put(0, 42)
        end = ring.seal()
        ring.put(1, 42)
        with self.assertRaises(BufferError):
            ring.put(2, 43)
        with self.assertRaises(BufferError):
            ring.put(3, 42)
        self.assertEqual(ring.read(end), [(0, 42)])
        self.assertEqual(ring.used(), 4)
        with self.assertRaises(ValueError):
            ring.read(end + 2)

    def test_bank_boundary_and_negative_control(self):
        for repeat, size in ((True, 4), (False, 6)):
            ring = Ring(6, repeat)
            for idx in range(14, 18):
                ring.put(idx, 0)
            self.assertEqual(ring.used(), size)
            with self.assertRaises(ValueError):
                ring.read(ring.seal() - 1)

    @staticmethod
    def trace():
        def event(field, pc, head, serial, arg=0):
            return RECORD.pack(field, 10, pc, arg, 65535, 0, 9, 9, 1, head, 0,
                               0, 0, 0, 0, 0, serial, 9)
        return [event(1, WRITE, 0, 9, 1), event(2, PLOT, 1, 9),
                event(2, ABANDON, 1, 9), event(2, PUBLISH, 1, 9, 10),
                event(3, WRITE, 1, 9, 2), event(3, PLOT, 2, 9),
                event(3, COMMIT, 2, 10), event(3, PUBLISH, 2, 10, 10)]

    def test_abandon_keeps_unpublished_writes(self):
        data = b"".join(self.trace())
        result = replay(data, 2, size=2)
        self.assertEqual((result["abandoned"], result["commits"], result["writes"]), (1, 1, 2))
        with self.assertRaises(BufferError):
            replay(data, 2, size=2, repeat=False)

    def test_bad_evidence(self):
        events = self.trace()
        for i in range(len(events)):
            with self.subTest(i=i), self.assertRaises(ValueError):
                replay(b"".join(events[:i] + events[i+1:]), 2)
        for data in (b"", b"".join(events)[:-1], b"".join(events[::-1])):
            with self.assertRaises(ValueError):
                replay(data, 2)
