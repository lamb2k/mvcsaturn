import unittest
from intro_windows import windows


class IntroTest(unittest.TestCase):
    def setUp(self):
        self.t = ["field gf tick pic req fills read active"] + [
            f"{i} {i} {i} {i} 0 1 1 {i if i==9 else 0}" for i in range(10)]
        self.c = ["field\tgf\tgtick\tshown\tromwait"] + [
            f"{i}\t{i}\t{i}\t{i}\t0" for i in range(10)]

    def test_end(self):
        self.assertEqual(windows(self.t,self.c,8),
                         [dict(first=0,gf=0,last=8,end_gf=8,intervals=8)])
        self.assertFalse(windows(self.t,self.c,9))

    def test_busy_or_frozen(self):
        self.t[4] = "3 3 3 3 2 1 1 0"
        self.t[7] = "6 5 6 6 0 1 1 0"
        self.c[7] = "6\t5\t6\t6\t0"
        self.assertEqual([r["first"] for r in windows(self.t,self.c,2)], [0,6])

    def test_activity(self):
        for i in range(5,11):
            self.t[i] = self.t[i].replace(" 0 1 1 ", " 0 1 2 ")
        for i in range(7,11):
            self.c[i] = self.c[i][:-1]+"1"
        self.assertEqual([r["intervals"] for r in windows(self.t,self.c,1)], [3,1,2])

    def test_invalid(self):
        for t,c in [(self.t[:-1],self.c[:-1]),(self.t,self.c[1:]),
                    (self.t[:3]+self.t[4:],self.c[:3]+self.c[4:])]:
            with self.assertRaises((ValueError,KeyError)):
                windows(t,c)

class TransferTest(unittest.TestCase):
    def setUp(self):
        self.t = ["field req rom active dst cap pic spriteHash pixels"] + [
            f"{i} {int(3<=i<=5)} 10 {i if i==8 else 0} 20 40 {i} {i%2} {int(2<=i<=6)}"
            for i in range(9)]

    def test_changes_and_hold(self):
        from intro_windows import transfer
        r = transfer(self.t,10)
        self.assertEqual(r["spriteHash"], dict(changes=2,longest_hold=1))
        self.assertEqual(r["pixels"], dict(changes=0,longest_hold=5))
        self.assertEqual(r["pending_samples"],3)

    def test_ambiguous(self):
        from intro_windows import transfer
        for i,j in [(5,1),(5,4),(2,1),(8,8)]:
            t = self.t.copy()
            row = t[i].split()
            row[j] = str(1-int(row[j]))
            t[i] = " ".join(row)
            with self.assertRaises(ValueError):
                transfer(t,10)
