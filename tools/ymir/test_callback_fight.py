from dataclasses import replace
import unittest

from callback_fight import check_fight, fight, raw_pad
from practice_delivery import Sample, map_ports


class CallbackFight(unittest.TestCase):
    def test_exact_deliveries(self):
        for player in (1, 2):
            for control in (True, False):
                expected = list(fight(player, without_hk=control))
                self.assertEqual(len(expected), 1731)
                self.assertEqual(expected[:6], [(1, 2)]*6)
                self.assertEqual(raw_pad(expected[0]), 0xbfff7fff)
                observed = []
                for i, pair in enumerate(expected):
                    raw = raw_pad(pair)
                    a, b, c = map_ports(raw, 1)
                    held = (~(a & 255 | b << 8) & 0x7ff,
                            ~(a >> 8 | (b & 48) << 4 | (c & 0x4000) >> 4) & 0x7ff)
                    observed.append(Sample(3604+i, 3613+i, 5644+i, 5644+i, raw, held))
                self.assertEqual(check_fight(observed, player, without_hk=control), 1731)
                for key in ('counter', 'head', 'raw', 'held'):
                    row = observed[0]
                    damaged = replace(row, **{key: (2, 1) if key == 'held' else getattr(row, key)^1})
                    with self.assertRaisesRegex(ValueError, "poll 3995"):
                        check_fight([damaged, *observed[1:]], player, without_hk=control)
                for other in (observed[1:], observed + observed[:1], observed[::-1]):
                    self.assertRaises(ValueError, check_fight, other, player, without_hk=control)

    def test_charged_down_moves_to_the_commanding_port(self):
        a, b = [list(fight(p, charged=True, reverse=True)) for p in (1, 2)]
        self.assertEqual(a[:1171], b[:1171])
        self.assertEqual(a[1171:1175], [(4, 0)]*4)
        self.assertEqual(b[1171:1175], [(0, 4)]*4)

    def test_alternate_prefix_and_control(self):
        for player in (1, 2):
            for reverse in (False, True):
                on = list(fight(player, charged=True, reverse=reverse))
                off = list(fight(player, charged=True, reverse=reverse, without_hk=True))
                self.assertEqual(len(on), 1951)
                self.assertEqual(on[:1075], list(fight(2, without_hk=True))[:1075])
                self.assertEqual(on[1075:1171], [(0, 0)]*96)
                self.assertEqual(on[-142:], [(0, 0)]*142)
                self.assertEqual(on[1177][player-1], player if reverse else 3-player)
                changes = [i for i, (x, y) in enumerate(zip(on, off)) if x != y]
                self.assertEqual(changes, [1179+29*k+j for k in range(22) for j in range(4)])
                for i in changes:
                    self.assertEqual(raw_pad(on[i]) ^ raw_pad(off[i]), 512 << (16*(player-1)))
        self.assertRaises(ValueError, list, fight(3, charged=True))
        self.assertRaises(ValueError, list, fight(1, reverse=True))
        self.assertRaises(ValueError, raw_pad, (0, 1024))
