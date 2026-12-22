import random
import unittest
import effect_reads as er


class EffectReads(unittest.TestCase):
    def setUp(self):
        self.buffers = (random.Random(7).randbytes(4096 * 12), b"Z" * 2050)
        self.cost = {}
        for buf in self.buffers:
            for size in (4096, 2048):
                for i in range(0, len(buf), size):
                    self.cost[er.stream(buf[i:i+size])] = size

    def test_split_and_align(self):
        for limit, count in ((4096, 13), (2048, 26)):
            reads = er.plan(self.buffers, self.cost, limit)
            er.verify(reads, self.buffers)
            self.assertGreater(len(reads), 1)
            self.assertEqual(sum(len(v) for _, v in reads), count)

    def test_no_budget(self):
        with self.assertRaises(KeyError):
            er.plan(self.buffers, {}, 4096)
        with self.assertRaises(ValueError):
            er.plan(self.buffers, self.cost, 2047)

    def test_corruption(self):
        reads = er.plan(self.buffers, self.cost, 2048)
        raw, costs = reads[-1]
        for broken in (raw[:-1], raw[:-1]+b"!", b"\0\0"+raw[2:],
                       raw[:2]+b"\xff\xff"+raw[4:], raw+bytes(2048)):
            with self.assertRaises(ValueError):
                er.verify(reads[:-1]+[(broken, costs)], self.buffers)
        with self.assertRaises(ValueError):
            er.verify(reads[:-1], self.buffers)
        with self.assertRaises(ValueError):
            er.verify(reads, self.buffers[::-1])

    def test_buffer_ownership(self):
        reads = [(b"", [1] * n) for n in (5, 2, 1)]
        self.assertEqual(er.schedule(reads, [3, 2, 4], 1), (16, 17))
        self.assertEqual(er.schedule(reads, [3, 2, 4], 2), (12, 13))
        for times in ([3, 2], [3, 2, 0], [1, 2, 3, 4]):
            with self.assertRaises(ValueError):
                er.schedule(reads, times, 2)

    def test_staging(self):
        image = bytes(8192)
        preload = b"z" * 4096
        reads = er.plan((image, preload), {er.stream(image[:4096]): 1, er.stream(preload): 1}, 1)
        start, margin = er.staged_layout(reads, image, preload, 3)
        self.assertEqual(start, 10240)
        self.assertTrue(2048 < margin < 4096)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            er.staged_layout(reads, image, preload, 2)
        with self.assertRaises(ValueError):
            er.staged_layout(reads, preload, image, 3)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            er.staged_layout(er.plan(self.buffers, self.cost, 4096),
                             *self.buffers, 1)


    def test_pinned_staging_input(self):
        for image, preload in ((bytes(360064), bytes(57856)), (b"", b"")):
            with self.assertRaisesRegex(ValueError, "source changed"):
                er.staged_st00(image, preload)

    def test_direct_pin(self):
        with self.assertRaisesRegex(ValueError, "extent"):
            er.direct_st00(bytes(360065), bytes(57856))
        with self.assertRaisesRegex(ValueError, "payload"):
            er.direct_st00(bytes(360064), bytes(57856))
