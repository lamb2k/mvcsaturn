import unittest
from ladder_drift import at_stop, differences


class Drift(unittest.TestCase):
    def setUp(self):
        self.pads = [(10, 1, 65528), (12, 2, 65528), (14, 3, 32760)]
        self.run = dict(candidates=[29], fights=[dict(
            wins=0, stage=8, p1=(18, 32), p2=(20, 8), field=12, counter=2, sample=2)])

    def test_clock_word_and_level_are_separate(self):
        trial = [self.pads[0], (13, 2, 65528), (15, 3, 32760), (16, 4, 7)]
        result = differences(self.pads, trial, 16, self.run, self.run)
        self.assertEqual(result["sample_clock"]["index"], 2)
        self.assertIsNone(result["sample_word"])
        self.assertEqual(result["first_held_difference"], (14, 15, 32760, 65528))
        self.assertEqual(result["different_fields"], 1)
        self.assertEqual(result["common_rows"], [29])

    def test_opponent_changes_even_when_pads_match(self):
        run = dict(candidates=[2], fights=[dict(self.run["fights"][0], p2=(12, 24))])
        result = differences(self.pads, self.pads+[(16, 4, 7)], 16, self.run, run)
        self.assertEqual(result["entries"][0]["changed"], ["p2"])
        self.assertFalse(result["common_rows"])
        self.assertIsNone(result["first_held_difference"])

    def test_missing_sample_is_not_a_button_change(self):
        result = differences(self.pads, self.pads[:2]+[(16, 4, 7)], 16, self.run, self.run)
        self.assertIsNone(result["sample_word"]["candidate"])
        self.assertEqual(result["different_fields"], 2)

    def test_short_capture(self):
        with self.assertRaises(ValueError):
            differences(self.pads, self.pads, 16, self.run, self.run)

    def test_stop_before_next_attempt(self):
        fights = self.run["fights"] + [dict(field=14)]
        samples = [(12, 2, 8, 0, 8), (14, 3, 8, 1, 2)]
        self.assertEqual(at_stop((self.pads, samples, []), fights, 13)["attempt"], 1)
        samples.insert(1, (13, 2, 12, 0, 8))
        self.assertNotIn("entry", at_stop((self.pads, samples, []), fights, 13))
        with self.assertRaises(ValueError):
            at_stop((self.pads, samples, []), fights, 15)
