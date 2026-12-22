import unittest

from practice_service import check_handoffs, service_window


def samples(attempt):
    start, field, head = (43, 6227, 4129) if attempt == 1 else (102, 6802, 4664)
    labels = ["stage", "choose", "handoff"]
    if attempt == 2:
        labels[2:2] = ["call", "ret", "call", "ret", "post"]
    out = []
    for i, name in enumerate(labels):
        r = [0]*103
        r[:5] = name, start+i, field, 3 if i < 2 else 4, attempt
        r[18:20] = 3-attempt, head
        if name == "handoff":
            r[2] += attempt-1
            r[5] = 0x279b894
            r[18] = 2
        out.append(tuple(r))
    return out


class QueueWindow(unittest.TestCase):
    def test_both_restarts(self):
        check_handoffs(samples(1), samples(2))

    def test_incomplete(self):
        self.assertRaises(ValueError, check_handoffs, samples(1), samples(2)[:-1])
        for lines in ([], ["op 106 1 2 0"], ["stage 1"], [""]):
            self.assertRaises(ValueError, service_window, lines, 4)

    def test_unsafe_substitutions(self):
        for attempt in (1, 2):
            for index in (1, 2, 4, 18, 19, 24, 25, 64):
                for position in range(len(samples(attempt))):
                    arms = [samples(1), samples(2)]
                    rows = arms[attempt-1]
                    r = list(rows[position])
                    r[index] ^= 1
                    rows[position] = tuple(r)
                    with self.subTest(attempt=attempt, index=index, position=position):
                        self.assertRaises(ValueError, check_handoffs, *arms)
