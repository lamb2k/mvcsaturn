import unittest

from effect_queue import EMPTY
from sound_deadlines import analyze, capacity, choose, pair, playback
from test_compare import capture


class SoundDeadlines(unittest.TestCase):
    def pick(self, **changes):
        args = dict(queue=[178, 611], ages={178: 29, 611: 7},
                    sectors={178: 5, 611: 3}, partial=0, idle=True,
                    space=True, lead=44150, rate=16000)
        return choose(**dict(args, **changes))

    def test_two_eligible_requests(self):
        self.assertEqual(self.pick(), 611)
        self.assertIsNone(self.pick(queue=[611, 178]))
        self.assertIsNone(self.pick(ages={178: 29, 611: 15}))
        self.assertIsNone(self.pick(ages={178: 51, 611: 7}))
        self.assertIsNone(self.pick(ages={178: 29}))
        self.assertEqual(self.pick(queue=[384, 329], ages={384: 24, 329: 62},
                                   sectors={384: 5, 329: 8}), 329)

    def test_protect_music_and_existing_work(self):
        for args in (dict(partial=1), dict(idle=False), dict(rate=0),
                     dict(lead=None), dict(lead=32768), dict(space=False),
                     dict(queue=[178, 611, 52]), dict(queue=[178, 178]),
                     dict(sectors={178: 11, 611: 3})):
            with self.subTest(args=args):
                self.assertIsNone(self.pick(**args))

    def test_require_unoccupied_space(self):
        q = [1, 2] + [EMPTY] * 6
        row = [0, 0, 0, 100, 1000, 900, 0, 0] + q
        clips = [(0, 0, 50)] * 3
        self.assertTrue(capacity(row, q, clips))
        self.assertFalse(capacity(row + [b"0:8:1000:2"], q, clips))
        self.assertFalse(capacity(row + [b"0:1:100:20"], q, clips))
        self.assertFalse(capacity(row, q[::-1], clips))
        row[5] += 1
        self.assertFalse(capacity(row, q, clips))

    def test_due_ticks_and_key_order_are_distinct(self):
        data = capture()
        data["phase.tsv"] = b""
        data["voices.tsv"] = (b"Q 50 1 10 311 7 5 7 0\n"
                              b"Q 51 2 11 350 8 4 8 123\n"
                              b"K 51 2 11 350 8 4 8 123\n"
                              b"Q 52 3 10 311 7 5 9 124\n"
                              b"K 52 3 10 311 7 5 9 124\n")
        checked, starts = playback(data.__getitem__)
        self.assertEqual(starts, [(350, 1), (311, 1)])
        self.assertEqual([e["due"] for e in checked], [7, 8])
        self.assertEqual([e["delay"] for e in checked], [2, 0])
        a = dict(checks=checked, starts=starts)
        b = dict(checks=checked[::-1], starts=starts)
        self.assertEqual(pair(a, b)["check_order_changes"], [0, 1])
        self.assertEqual(pair(a, b)["start_order_changes"], [])

    def test_cancellation_requires_an_observation(self):
        data = capture()
        data["voices.tsv"] = b"Q 50 1 10 611 7 5 38 0\n"
        data["phase.tsv"] = b""
        self.assertEqual(playback(data.__getitem__)[0][0]["status"], "unresolved")
        data["phase.tsv"] = (b"M 50 1 101341816 0 0 0 611 4294967295" +
                             b" 0"*16 + b" 65535"*8 + b"\n")
        self.assertEqual(playback(data.__getitem__)[0][0]["status"], "cancelled")

    def test_two_requests_observed_delivery_is_not_a_prediction(self):
        data = capture()
        slots = b" 178 611" + b" 65535"*6
        data["voices.tsv"] = (b"Q 21 1 10 178 50 1 50 0\n"
                              b"Q 43 2 11 611 72 2 72 0\n"
                              b"C 49 2 1024 64000 0 0 0" + slots + b"\n")
        data["phase.tsv"] = b"".join(
            row + b" 0"*16 + slots + b"\n" for row in (
                b"M 50 3 101341816 0 0 0 178 29",
                b"M 50 3 101341816 0 0 0 611 7",
                b"S 50 3 2680900 0 0 0 0 15"))
        data["snd.tsv"] = b"field s6 s21\n" + b"".join(
            f"{i} 0 {int(i >= 20)}\n".encode() for i in range(1, 4002))
        data["flow.tsv"] = (b"50 3 38376504 15 2 45 44150 0 16000 0 0"
                            b" 0 0 0 1 0 0 0 0 0 0\n")
        data["ldchk.tsv"] = b"64 S read SND18.BIN 37 5 10240 same digest\n"
        clips = [(0, 0, 50)] * 612
        clips[178] = (9, 37*2048, 10240)
        clips[611] = (3, 11*2048, 5364)
        result = analyze(data.__getitem__, (clips,))
        candidate, = result["proposals"]
        self.assertEqual(candidate["proposed_first"], 611)
        self.assertEqual(candidate["slack"], {178: 61, 611: 23})
        self.assertEqual(result["deliveries"][0]["sector"], 37)
        self.assertEqual(result["starts"], [])
        self.assertEqual(result["music_start"], 19)
        data["ldchk.tsv"] = data["ldchk.tsv"].replace(b"same", b"bad")
        with self.assertRaisesRegex(ValueError, "Unverified delivery"):
            analyze(data.__getitem__, (clips,))
