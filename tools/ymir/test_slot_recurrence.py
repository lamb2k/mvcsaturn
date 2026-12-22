import unittest

from slot_recurrence import Sample, recurrence


def fixture():
    return [
        Sample(10, 0, (None, 2), None, True),
        Sample(11, 1, (1, 2), None, True),
        Sample(12, 1, (None, 2), (1, 1), True),
        Sample(13, 2, (None, 1), None, True),
        Sample(14, 2, (1, None), None, True),
        Sample(15, 3, (1, 3), None, True),
    ]


class Recurrence(unittest.TestCase):
    def test_boundaries_and_migration(self):
        result = recurrence(iter(fixture()))
        self.assertEqual(result, dict(pairs=1, arrivals=2, repeated=2, previously_absent=1,
                                     fields=2, request_fields=0,
                                     preceded_by_request=1, distinct_repeats_per_pair_sum=1,
                                     pairs_with_repeats=1))
        self.assertEqual(recurrence(fixture()[:-1]), {})

    def test_request_crossing_and_inside_window(self):
        # The second interval is [13,16). Request observed at 13 and 14.
        rows = fixture()[:3] + [
            Sample(13, 2, (None, 2), (1, 1), True),
            Sample(14, 2, (None, 2), (1, 1), True),
            Sample(15, 2, (None, 1), None, True),
            Sample(16, 3, (None, 1), None, True)]
        result = recurrence(rows)
        self.assertEqual((result["fields"], result["request_fields"]), (3, 2))
        self.assertNotIn("bounded_requests", result)
        rows[2] = rows[2]._replace(pending=None)
        result = recurrence(rows)
        self.assertEqual((result["bounded_requests"], result["bounded_request_fields"]), (1, 2))
        rows[5] = rows[5]._replace(pending=(1, 1))
        result = recurrence(rows)
        self.assertEqual(result["pending_at_arrival"], 1)
        self.assertNotIn("request_fields", result)

    def test_closing_arrival_is_not_in_the_measured_interval(self):
        rows = fixture()[:3]
        rows[2] = rows[2]._replace(pending=None)
        rows.extend([
            Sample(13, 2, (None, 2), (1, 1), True),
            Sample(14, 2, (None, 2), (1, 1), True),
            Sample(15, 3, (None, 1), None, True),
        ])
        result = recurrence(rows)
        self.assertEqual(result["fields"], 2)
        self.assertNotIn("repeated", result)
        self.assertNotIn("bounded_request_fields", result)
        rows.append(Sample(16, 4, (None, 1), None, True))
        result = recurrence(rows)
        self.assertEqual(result["arrivals"], 1)
        self.assertNotIn("repeated", result)

    def test_adjacent_pairs_and_request_target(self):
        rows = fixture()
        rows[2] = rows[2]._replace(pending=(1, 0))
        rows.append(Sample(16, 4, (1, None), None, True))
        result = recurrence(rows)
        self.assertEqual((result["pairs"], result["arrivals"], result["repeated"],
                          result["preceded_by_request"]), (2, 3, 2, 0))

    def test_context_and_multistep(self):
        for i in range(6):
            rows = fixture()
            rows[i] = rows[i]._replace(context_ok=False)
            self.assertEqual(recurrence(rows), {"bad_context": 1})
        for i in (1, 3, 5):
            rows = fixture()
            rows[i:] = [r._replace(tick=r.tick+1) for r in rows[i:]]
            self.assertEqual(recurrence(rows), {"multistep": 1})

    def test_invalid_trace(self):
        for change in (dict(owners=(1, 1)), dict(owners=(1,)), dict(field=14),
                       dict(tick=0), dict(pending=(2, 2)), dict(pending=(-1, 0))):
            rows = fixture()
            rows[2] = rows[2]._replace(**change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                recurrence(rows)
