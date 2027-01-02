from unittest import TestCase

from effect_queue import EMPTY, append_index, audit


class QueueTest(TestCase):
    def test_reserve_only_a_vacant_slot(self):
        cases = 0
        for mask in range(256):
            queue = tuple(i if mask >> i & 1 else EMPTY for i in range(8))
            for i in range(8):
                if queue[i] != EMPTY:
                    continue
                dest = append_index(queue, i)
                deep = append_index(queue, i, deep_only=True)
                self.assertEqual(deep, dest if mask & 0xfc else i)
                self.assertEqual(queue[dest], EMPTY)
                if queue[-1] != EMPTY or not any(v != EMPTY for v in queue[i+1:]):
                    self.assertEqual(dest, i)
                else:
                    self.assertGreater(dest, i)
                    self.assertTrue(all(v == EMPTY for v in queue[dest:]))
                    self.assertNotEqual(queue[dest-1], EMPTY)
                cases += 1
        self.assertEqual(cases, 1024)

    def test_enqueue_and_control(self):
        request = b"8377 553 338 0 65535 125 65535 65535 65535 65535 65535 65535 "
        new = audit(request + b"2", True)
        self.assertEqual(new["changes"][0]["older"], [125])
        self.assertEqual(audit(request + b"0", False), new)
        with self.assertRaises(ValueError):
            audit(request + b"0", True)

    def test_no_tail(self):
        row = b"14 4 8 2 1 2 65535 65535 65535 65535 65535 9 2"
        self.assertEqual(audit(row, True)["blocked"], 1)

    def test_deep_only(self):
        early = b"15 4 8 0 65535 2 65535 65535 65535 65535 65535 65535 0"
        late = b"16 5 9 0 65535 65535 3 65535 65535 65535 65535 65535 3"
        report = audit(early + b"\n" + late, True, deep_only=True)
        self.assertEqual(report["blocked"], 0)
        self.assertEqual([r["clip"] for r in report["changes"]], [9])
        with self.assertRaises(ValueError):
            audit(early, True)
        with self.assertRaises(ValueError):
            audit(late[:-1] + b"0", True, deep_only=True)

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            append_index([1] * 8, 3)
        with self.assertRaises(ValueError):
            audit(b"1 2 42 0 65535 42 1 2 3 4 5 6 0", True)
        with self.assertRaises(ValueError):
            audit(b"1 2 42", True)
