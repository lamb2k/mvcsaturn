import unittest

from practice_opening import compare, STAGE3_REFERENCE


def pair(side=1):
    row = dict(field=10, mode=8, clip_route=side, clip_epoch=1, stage=3,
               point1=0xff3000, point2=0xff3400, reserve1=0x3800, reserve2=0x3c00,
               team1=0x120018, team2=0x14000e, helper1=28, helper2=76, timer=38401)
    for i, fighter in enumerate((18, 20, 24, 14)):
        row[f'p{i}x52'] = fighter
        row[f'p{i}x9c'] = (28, 76)[i % 2]
        row[f'p{i}x270'] = 144
        row[f'p{i}x2c6'] = (9-i % 2) << 8
    return [row, dict(row, field=80, clip_route=side+2, clip_epoch=2, timer=39208)]


class TestOpening(unittest.TestCase):
    def test_only_at_start(self):
        for side in (1, 2):
            a, b = pair(side)
            b['p1x2c6'] += 1
            tag = dict(a, field=11, point1=0xff3800, reserve1=0x3000, p0x270=30)
            result = compare([a, tag, b], 10, 80, side)
            self.assertEqual(result['timer_words'], [38401, 39208])
            self.assertEqual(result['resource_low_bytes'][1][1], 1)
            self.assertEqual(result['observed']['p1uses'], 8)

    def test_either_start(self):
        changes = [dict(point1=0xff3800, reserve1=0x3000),
                   dict(point2=0xff3c00, reserve2=0x3400),
                   dict(point1=0xff3400), dict(reserve1=0x3000),
                   dict(reserve2=0xff3c00), dict(stage=4), dict(mode=9),
                   dict(clip_route=2), dict(clip_epoch=0)]
        for i in range(4):
            for offset, value in [('270', 143), ('2c6', 0), ('52', 3), ('9c', 11)]:
                changes.append({f'p{i}x{offset}': value})
        for arm in (0, 1):
            for change in changes:
                rows = pair()
                rows[arm].update(change)
                with self.subTest(arm=arm, change=change), self.assertRaises(ValueError):
                    compare(rows, 10, 80, 1)

    def test_common_wrong_start_requires_reference(self):
        expected = STAGE3_REFERENCE
        self.assertTrue(compare(pair(), 10, 80, 1, expected=expected)['reference_checked'])
        rows = pair()
        for row in rows:
            row.update(point2=0xff3c00, reserve2=0x3400)
        compare(rows, 10, 80, 1)
        with self.assertRaises(ValueError):
            compare(rows, 10, 80, 1, expected=expected)

    def test_malformed(self):
        a, b = pair()
        for rows in ([b, a], [a], [a, a, b]):
            with self.assertRaises(ValueError):
                compare(rows, 10, 80, 1)
        for key in a:
            bad = dict(a)
            del bad[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare([bad, b], 10, 80, 1)
        for value in (True, '144', -1, 65536):
            with self.assertRaises(ValueError):
                compare([dict(a, p2x270=value), b], 10, 80, 1)
