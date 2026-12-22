"""Synthetic observations only. No private archive required."""
import unittest
from pathlib import Path
from unittest.mock import patch

from stop_order import NEUTRAL, OP, PATH, START, Row, report, verify, verify_release, verify_seal
from test_practice_delivery import transaction


def fixture():
    # Independent one-based observation indices for each state transition.
    rows = []
    trace = []
    for field, path in enumerate(PATH, 6774):
        for pc in path:
            i = len(rows)+1
            values = dict.fromkeys(Row._fields, 0)
            p1 = 5053 + sum(i >= j for j in (24, 51, 79, 94, 108))
            p2 = 5053 + sum(i >= j for j in (25, 52, 80, 95, 109))
            values.update(seq=i, field=field, pc=pc, op=OP.get(pc, 0), poll1=p1, poll2=p2,
                          raw=NEUTRAL if i < 78 else START, last=NEUTRAL, route=2, epoch=1,
                          count=349+(i >= 18)+(i >= 44)+(i >= 72),
                          gf=4510+(i >= 20)+(i >= 46)+(i >= 74),
                          head=4500+(i >= 12)+(i >= 38)+(i >= 66),
                          depth=int(7 <= i < 12 or 33 <= i < 38 or 61 <= i < 66),
                          current=NEUTRAL, pub=int(i in (12, 38, 66)),
                          irq=int(i in (19, 45, 46, 73)), freeze=int(i >= 84),
                          parked=int(i >= 91), screen=(i >= 84)+(i >= 100),
                          owner=1 if i >= 84 else 255, enter=4513 if i >= 91 else 4161,
                          q0=NEUTRAL, q1=NEUTRAL, q2=NEUTRAL, q3=NEUTRAL,
                          io0=65535, io1=65535, io2=65535)
            if pc in (1, 2):
                values['op'] = 0xf7f8 if pc == 2 and field > 6774 else 0xfff8
            if i in (7, 33, 61):
                values.update(delay=1, prev=0x6018fe0)
            if i in (8, 34, 62):
                values['prev'] = 0x6018fe2
            if i in (20, 47, 74):
                values['prev'] = 0x6018f0a
            if i in (87, 103, 116):
                values['prev'] = 0x6018fca
            if i in (10, 22, 36, 49, 64, 76, 89, 105, 118):
                values.update(retired=1, prev=0x6018f1a)
                rows[-1] = rows[-1]._replace(pr=pc)
            if i in (11, 37, 65):
                values['pr'] = 0x6019506
            if i in (13, 14, 15, 39, 40, 41, 67, 68, 69):
                values['r4'] = NEUTRAL
            if i in (18, 44, 72):
                values.update(prev=0x28f1e6, op=0x7f04)
            if i in (57, 83):
                values['r0'] = 1 if i == 57 else 2
            if i in (84, 100, 113):
                values['prev'] = 0x28eabc
            if i in (85, 86, 101, 102, 114, 115):
                values['r0'] = 1
            rows.append(Row(**values))
        trace.append(dict(field=field, pad1=65528, pad2=63480 if field >= 6775 else 65528,
                          poll1=field-1720, poll2=field-1720, iq=0, iq_pub=0,
                          iq_age=0, iq_h=4502+int(field >= 6776), iq_cur_raw=NEUTRAL,
                          raw=NEUTRAL if field < 6776 else START, gf=4512+int(field >= 6776),
                          clip_route=2, clip_epoch=1, clip_size=351+int(field >= 6776),
                          owner=255 if field < 6776 else 1, freeze=int(field >= 6776),
                          screen=int(field >= 6776)+int(field >= 6778),
                          parked=int(field >= 6777), enter=4513 if field >= 6777 else 4161,
                          handed=1, done=1))
    events = []
    for i, f in enumerate((6774, 6774, 6776)):
        for e in transaction(4501+i, 4510+i, f):
            e.update(route=2, current=NEUTRAL, count=349+i+e['inside'],
                     io0=65535, io1=65535, io2=65535, word1=0, word2=0)
            if e['kind'] == 'irq':
                e.update(r5=0, pr=0x6019506)
            if e['kind'] == 'pad':
                e['r4'] = NEUTRAL
            events.append(e)
    return rows, trace, events


def release_fixture():
    entries = []
    for i in range(64):
        field = 6936+i if i < 19 else (6938+i if i < 59 else 6937+i)
        group = transaction(4504+i, 4513+i, field)
        for row in group:
            row.update(route=0, current=NEUTRAL, count=352,
                       io0=65535, io1=65535, io2=65535, word1=0, word2=0)
        group[0].update(pr=0x6019506, r5=0)
        group[1]['r4'] = NEUTRAL
        if i in (0, 18, 62):
            group[-1]['field'] += 1
        if i == 59:
            for row in group[1:]:
                row['field'] += 1
        entries.extend(group if i < 63 else group[:2])
        if i == 18:
            entries.append(dict(group[-1], kind='fill', inside=0, gf=4532))
    trace = []
    for field in range(6936, 7001):
        if field <= 6956:
            n = min(19, field-6935)
        elif field <= 6995:
            n = field-6937
        else:
            n = field-6936
        trace.append(dict(field=field, gf=4513+n-int(field in (6936, 6954, 6996, 6999, 7000)),
                          iq_h=4503+n, iq=int(field == 6957), iq_cur_raw=NEUTRAL,
                          iq_age=0, iq_pub=0, masterPC=0x28efb0 if field == 6996 else 0))
    return trace, entries


class TestStopOrder(unittest.TestCase):
    def setUp(self):
        self.rows, self.trace, self.events = fixture()

    def test_order_only_without_rewriting_empty_snapshot(self):
        self.assertEqual(verify(self.rows, self.trace, self.events), 'ORDER_CONSISTENT_ONLY')
        self.assertEqual(self.trace[1]['iq'], 0)

    def test_release_with_incomplete_last_delivery(self):
        trace, entries = release_fixture()
        self.assertEqual(verify_release(trace, entries), 63)
        for i, key in ((0, 'queue'), (1, 'r4'), (9, 'word2'), (10, 'field'),
                       (209, 'field'), (-2, 'r5'), (-2, 'gf'), (-1, 'r4'),
                       (-1, 'head'), (-1, 'route'), (-1, 'count'), (-1, 'inside')):
            bad = entries.copy()
            bad[i] = dict(entries[i], **{key: entries[i][key] ^ 1})
            with self.subTest(i=i, key=key), self.assertRaises(ValueError):
                verify_release(trace, bad)
        for field, key in ((6936, 'gf'), (6957, 'iq'), (6996, 'iq_h'),
                           (6996, 'masterPC'), (7000, 'gf'), (7000, 'iq_h')):
            i = field-6936
            bad = trace.copy()
            bad[i] = dict(trace[i], **{key: trace[i][key] ^ 1})
            with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                verify_release(bad, entries)
        for bad in (entries[:-1], entries[:-2], entries+[entries[-4]]):
            with self.assertRaises(ValueError):
                verify_release(trace, bad)

    def test_seal_through_capture_end(self):
        menu = dict(self.trace[-1], mode=8, clip_serial=0, clip_state=0)
        hold = dict(menu, screen=7, clip_route=0, clip_serial=1,
                    clip_state=(352 << 16) | 1, raw=NEUTRAL ^ (0x400 << 16))
        live = dict(hold, screen=0, owner=255, freeze=0, parked=0, raw=NEUTRAL)
        trace = ([dict(menu, field=f) for f in range(6778, 6928)]
                 + [dict(hold, field=f) for f in range(6928, 6936)]
                 + [dict(live, field=f, iq_h=4504+f-6936, gf=4513+f-6936,
                         iq=int(f == 6957)) for f in range(6936, 7001)])
        verify_seal(trace)
        for field in (6778, 6927, 6928, 6935, 6936, 7000):
            for key in ('field', 'clip_epoch', 'clip_serial', 'clip_route', 'clip_size',
                        'clip_state', 'owner', 'screen', 'freeze', 'parked'):
                bad = trace.copy()
                bad[field-6778] = trace[field-6778].copy()
                bad[field-6778][key] ^= 0x10000 if key == 'clip_state' else 1
                with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                    verify_seal(bad)
        for bad in (trace[1:], trace[:-1], trace[:150]+trace[151:]):
            with self.assertRaises(ValueError):
                verify_seal(bad)
        for field, key in ((6927, 'iq'), (6928, 'gf'), (6935, 'raw'), (6936, 'raw')):
            bad = trace.copy()
            bad[field-6778] = trace[field-6778].copy()
            del bad[field-6778][key]
            with self.assertRaises(ValueError):
                verify_seal(bad)

    def test_no_borrowed_witness(self):
        with patch.object(Path, 'is_file', return_value=False):
            with self.assertRaisesRegex(ValueError, 'missing same-capture'):
                report(Path('part/pause'))
        with patch.object(Path, 'is_file', return_value=True), \
                patch.object(Path, 'read_bytes', return_value=b'other batch'):
            with self.assertRaisesRegex(ValueError, 'changed manifest'):
                report(Path('part/pause'))

    def test_missing_duplicate_reordered(self):
        for i, row in enumerate(self.rows):
            with self.assertRaises(ValueError):
                verify(self.rows[:i]+self.rows[i+1:], self.trace, self.events)
            with self.assertRaises(ValueError):
                verify(self.rows[:i]+[row]+self.rows[i:], self.trace, self.events)
        for i in range(1, len(self.rows)):
            swapped = self.rows.copy()
            swapped[i-1], swapped[i] = swapped[i]._replace(seq=i), swapped[i-1]._replace(seq=i+1)
            with self.assertRaises(ValueError):
                verify(swapped, self.trace, self.events)

    def test_bad_event_payloads(self):
        for seq, col in ((43, 'op'), (46, 'irq'), (47, 'prev'), (48, 'pr'), (49, 'retired'), (54, 'depth'),
                         (60, 'raw'), (61, 'delay'), (62, 'q2'), (65, 'r5'),
                         (66, 'pub'), (68, 'r4'), (70, 'io2'), (71, 'count'),
                         (72, 'held'), (72, 'edge'), (72, 'prev'), (73, 'w1'),
                         (74, 'gf'), (76, 'retired'), (77, 'raw'), (78, 'raw'),
                         (80, 'op'), (82, 'last'), (83, 'r0'), (83, 'freeze'),
                         (84, 'owner'), (85, 'r0'), (87, 'depth'), (91, 'enter'),
                         (100, 'parked'), (119, 'epoch')):
            with self.subTest(seq=seq, column=col), self.assertRaises(ValueError):
                bad = self.rows.copy()
                r = bad[seq-1]
                bad[seq-1] = r._replace(**{col: getattr(r, col) ^ 1})
                verify(bad, self.trace, self.events)

    def test_cross_channel_disagreement(self):
        for i, col in ((1, 'iq'), (2, 'raw'), (2, 'clip_size'), (3, 'done'), (4, 'screen')):
            with self.assertRaises(ValueError):
                t = [r.copy() for r in self.trace]
                t[i][col] ^= 1
                verify(self.rows, t, self.events)
        for i, col in ((0, 'route'), (-11, 'queue'), (-11, 'r5'), (-10, 'r4'),
                       (-2, 'word1'), (-1, 'count')):
            with self.assertRaises(ValueError):
                e = [r.copy() for r in self.events]
                e[i][col] ^= 1
                verify(self.rows, self.trace, e)
        with self.assertRaises(ValueError):
            verify(self.rows, self.trace, self.events[:-1])
