import unittest

from quiet_fields import select, summarize


class QuietFields(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(field=i, tick=i, pic=i//2, req=0, fills=2, pcm_frames=i*735,
                          spriteHash=i%2) for i in range(13)]
        self.log = ["field\tshown\tgtick\tromwait"] + [
            f"{i}\t{i//2}\t{i}\t0" for i in range(13)]

    def test_trim(self):
        self.rows[6]["req"] = 2
        ids = list(select(self.rows, self.log))
        self.assertEqual(ids, [2, 9])
        stats = summarize(self.rows, ids)
        self.assertEqual(stats["longest_run"], 1)
        self.assertEqual(stats["per_pcm_second"], dict(tick=60, pic=30, spriteHash=60))

    def test_wait_and_fill(self):
        for row in self.rows[5:]:
            row["fills"] += 1
        self.log[10:] = [line[:-1]+"1" for line in self.log[10:]]
        self.assertEqual(list(select(self.rows, self.log, 0)), [0,1,2,3,5,6,7,9,10,11])
        self.assertIsNone(summarize(self.rows, select(self.rows, self.log))["per_pcm_second"])

    def test_bad_inputs(self):
        for log in (self.log[:-1], self.log[:4]+self.log[3:],
                    self.log[:-1]+["12\t5\t12\t0"],
                    self.log[:2]+["1\t0\t1\t1"]+self.log[3:]):
            with self.assertRaises(ValueError):
                list(select(self.rows, log))
        with self.assertRaises(ValueError):
            list(select(self.rows, self.log, -1))
        with self.assertRaises(ValueError):
            summarize(self.rows, [1,1])
