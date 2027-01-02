from unittest import TestCase

from compare import STEP
from effect_wait import CANCEL, DEMAND, EMPTY, REQUEST, inspect_wait, report


def event(field, pc, slots, partial=0, sectors=0):
    row = [field, 7, pc, 0, 0, 0, 37, CANCEL] + [0]*14 + [partial, sectors] + slots
    cpu = "M" if pc == REQUEST else "S"
    return (cpu + " " + " ".join(map(str, row)) + "\n").encode()


class WaitTest(TestCase):
    def test_service_before_cancellation(self):
        queue = [60, EMPTY, 37] + [EMPTY]*5
        data = (event(5, DEMAND, queue) + event(6, DEMAND, queue, 37, 2)
                + event(7, REQUEST, queue) + event(8, DEMAND, queue))
        window = inspect_wait(data, 37, 6, 7)
        self.assertEqual(window["slots"], [2])
        self.assertEqual(window["cancellations"], [7])
        self.assertEqual(window["service_entries"], [
            dict(field=6, step=6, slot=2, lower_slots=[60], resuming=37)])

    def test_bad_rows(self):
        row = event(7, DEMAND, [EMPTY]*8)
        for data in (row.replace(b"S", b"M"), row + b"S 5",
                     row + event(3, DEMAND, [EMPTY]*8)):
            with self.assertRaises(ValueError):
                inspect_wait(data, 37, 6, 7)

    def test_distinct_occurrence(self):
        step = [" ".join(STEP)]
        for i in range(4001):
            step.append(" ".join(map(str, [i, 1+i] + [0]*(len(STEP)-2))))
        data = {
            "step.tsv": "\n".join(step).encode(),
            "voices.tsv": (b"Q 6 6 100 37 100 5 100 0\n"
                           b"Q 7 7 120 37 101 6 101 0\n"
                           b"Q 8 7 120 37 101 6 132 0\n"),
            "phase.tsv": event(8, REQUEST, [37]+[EMPTY]*7),
        }
        answer = report(data.__getitem__, 4000, 37, 2)
        self.assertEqual(answer["checks"], 2)
        self.assertEqual(answer["last_age"], 31)
        self.assertEqual(answer["queue"]["cancellations"], [8])
        with self.assertRaises(ValueError):
            report(data.__getitem__, 4000, 37, 3)
