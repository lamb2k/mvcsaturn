import unittest

from cadence_votes import check_recovery, verify


def trace(distinct, quiet=1):
    start = dict(field=10, mode=1, force=0, down=3, win=32, hist=0, nmiss=0,
                 miss60=0, hands60=0, to30=0, to60=0, flips=40, handed=20)
    hand, last, history, misses = 20, 38, 0, 0
    lines = []
    # Two misses on hand 21. One new busy decision follows each later
    # successful handoff. In the long case the first vote expires.
    busy = [0, 1, 1] + [0]*quiet + [1]
    if distinct:
        busy += [0, 1]
    if quiet > 32:
        busy += [0, 1]
    for i, late in enumerate(busy):
        flip = 41+i
        vote = late if not distinct or i != 2 else 0
        args = [10+i//2, 235+i%2, 100+i, flip, hand, hand-late, flip-last,
                history, history.bit_count(), misses, hand-20, vote, int(distinct),
                last, late, (history << 1) & 0xffffffff, 0x252b]
        lines.append(" ".join(map(str, args)))
        if not late:
            hand += 1
            last = flip
        history = args[15] | vote
        misses += late
    end = dict(start, field=11+len(lines)//2, flips=flip, miss60=misses,
               hands60=hand-20, handed=hand, to30=1, to60=1)
    return lines, start, end


class CadenceTests(unittest.TestCase):
    def test_recovery_resets_and_respects_budget(self):
        reports, rows = [], []
        for i in range(65):
            clean = i if i <= 31 else (i-32) % 32
            reports.append(dict(field=i+10, hand=i+1, need=120, clean=clean,
                                work=3730 if i == 31 else 3729, dec=1, took=0))
            if i != 31:
                rows.append(f"{i+10} {i+1} {clean+1} 120 {32 if i == 63 else 120} 1")
        self.assertEqual(check_recovery(reports, rows, armed=True), [(73, 64)])
        for bad in (rows[:-1], rows+rows[-1:], rows[:31]+rows[32:]):
            with self.assertRaises(ValueError):
                check_recovery(reports, bad, armed=True)
        reports[31]["dec"] = 2
        with self.assertRaises(ValueError):
            check_recovery(reports, rows, armed=True)

    def test_one_outstanding_picture_two_deadlines(self):
        stock, = verify(*trace(False), distinct=False)
        trial, = verify(*trace(True), distinct=True)
        self.assertEqual(stock["late"], {21: 2, 22: 1})
        self.assertEqual(trial["late"], {21: 2, 22: 1, 23: 1})
        self.assertEqual(trial["suppressed"], [(11, 102, 43, 21)])
        self.assertEqual(trial["last"]-stock["last"], 2)

    def test_vote_expires(self):
        run, = verify(*trace(True, 34), distinct=True)
        self.assertEqual(run["last"], 82)
        self.assertEqual(sum(run["late"].values()), 5)

    def test_elapsed_lines_since_success(self):
        lines, start, end = trace(True)
        rows = [list(map(int, line.split())) for line in lines]
        # Cross VCNT 232, then wrap VCNT to zero inside the same field.
        # On the same hand, a 197-line miss is ignored and 198 counts.
        history = 0
        for row, (field, vcnt) in zip(rows, [(10, 231), (11, 165), (11, 166),
                                             (11, 200), (12, 190), (12, 200),
                                             (13, 190)], strict=True):
            row[:2] = field, vcnt
            row[7:9] = history, history.bit_count()
            row[11] = int(row[14] and vcnt != 165)
            row[15] = history << 1
            history = row[15] | row[11]
        lines = [" ".join(map(str, row)) for row in rows]
        end["field"] = 14
        run, = verify(lines, start, end, distinct=False, minimum_lines=198)
        self.assertEqual(run["suppressed"], [(11, 101, 42, 21)])
        self.assertEqual(sum(run["late"].values()), 4)
        for policy, limit in [(False, 197), (False, 199), (True, 198), (False, -1)]:
            with self.assertRaises(ValueError):
                verify(lines, start, end, distinct=policy, minimum_lines=limit)

    def test_reject_partial_wrong_site_and_wrong_policy(self):
        rows, start, end = trace(True)
        for partial in (rows[1:], rows[:-1], rows[:3]+rows[4:], rows[::-1], []):
            with self.assertRaises(ValueError):
                verify(partial, start, end, distinct=True)
        for column in (0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16):
            row = rows[2].split()
            row[column] = str(int(row[column])+1)
            with self.subTest(column=column), self.assertRaises(ValueError):
                verify(rows[:2]+[" ".join(row)]+rows[3:], start, end, distinct=True)
        for k in ("force", "miss60", "hands60", "to30", "to60"):
            with self.assertRaises(ValueError):
                verify(rows, start, dict(end, **{k: end[k]+1}), distinct=True)
