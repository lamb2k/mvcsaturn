import unittest

from functools import partial

from practice_outcome import checkpoints as read_checkpoints, compare

checkpoints = partial(read_checkpoints, first_irq=65534)


def trace(health, start=10):
    for i, hp in enumerate(health):
        words = [0]*118
        words[0] = 8
        words[24] = words[80] = (65535+i) % 65536
        words[28+13+9] = hp
        for pc in ("60497c0", "604607c"):
            yield f"{start+i} {pc} 2f86 0 " + " ".join(f"{v:x}" for v in words)


class OutcomeTests(unittest.TestCase):
    def test_different_damage_after_equal_prefix(self):
        take = checkpoints(trace([125]*401+[114]*3), 10, 413)
        play = checkpoints(trace([125]*401+[115]*2, 30), 30, 432)
        result = compare(take, play)
        self.assertEqual(result["paired"], 403)
        self.assertEqual(result["unpaired"], (1, 0))
        self.assertEqual(result["first_health"], 401)
        self.assertEqual(result["differences"][0x3670]["count"], 2)
        self.assertEqual(result["changes"][1], [(401, 431, 0x3670, 125, 115)])

    def test_late_equal_damage(self):
        a = checkpoints(trace([125, 114, 114]), 10, 12)
        b = checkpoints(trace([125, 125, 114]), 10, 12)
        result = compare(a, b)
        self.assertEqual(result["differences"][0x3670]["count"], 1)
        self.assertEqual(result["changes"][1][0][0], 2)

    def test_do_not_discard_unpaired_hit(self):
        a = checkpoints(trace([125, 125, 114]), 10, 12)
        b = checkpoints(trace([125, 125]), 10, 11)
        result = compare(a, b)
        self.assertIsNone(result["first_health"])
        self.assertEqual(result["unpaired"], (1, 0))
        self.assertEqual(result["changes"][0][0][-1], 114)

    def test_bad_trace(self):
        rows = list(trace([125, 125, 114]))
        for bad in (rows[:-1], rows[:-2], rows[1:], rows[2:], rows[:2]+rows[4:],
                    rows[:3]+[rows[3].replace(" 7d ", " 7e ")]+rows[4:],
                    rows[:1]+rows[:1]+rows[1:], rows[::-1]):
            with self.assertRaises(ValueError):
                checkpoints(bad, 10, 12)
