import unittest

from program_bursts import bursts


class ProgramBurstTest(unittest.TestCase):
    def test_order_and_boundaries(self):
        fields = [i*10 for i in range(4001)]
        groups = {414: (39, 5), 419: (40, 5)}
        def cmd(field, offset=419, label="first_program", count=5):
            return field, field+1, label, (1000+offset, count)
        def check(rows):
            return list(bursts(rows, fields, 1000, groups))
        self.assertEqual(check([cmd(50), cmd(51, 414, "repeat_program")]),
                         [(5, [(40, 419, 5, 1), (39, 414, 5, 1)])])
        for op in ("cut_program", "first_data", "first_music"):
            self.assertFalse(check([cmd(55), cmd(56, label=op), cmd(57)]))
        self.assertFalse(check([cmd(42), cmd(45), cmd(59), cmd(60), cmd(39996), cmd(39999)]))
        with self.assertRaises(ValueError):
            check([cmd(54, count=4)])

    def test_same_field_updates(self):
        fields = [i*10 for i in range(4001)]
        fields[6] = fields[5]
        sample = [(50, 50, "first_program", (1200, 3))]*2
        result = list(bursts(sample, fields, 1000, {200: (3, 3)}))
        self.assertEqual(result, [(6, [(3, 200, 3, 0)]*2)])
