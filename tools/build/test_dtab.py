"""test_dtab.py DISPATCH_C : the split dispatch table (lane palfit, tools/build/lift_sh2.py, saturn/rt/rt.c dtab_find) against the {a, f} table it replaces.

Reads the dispatch.c a build wrote (MVC_CODE_OUT/sh2/dispatch.c): mvc_dtab_blk, mvc_dtab_lo, mvc_dtab_f. Checks that entry m of block b is the function f_<address> with that address, that the entries are sorted,
that a lookup written like rt.c dtab_find finds every function address and nothing else (a sweep of every address under 4 MB, and addresses near the entries and at or above 4 MB; ten odd addresses are functions of the old table too), and prints the size
of the table against the 8 byte entries.
usage: python -I tools/build/test_dtab.py path/to/dispatch.c"""
import re
import sys


def check(path):
    with open(path, errors="replace") as stream:
        t = stream.read()
    blk = [int(x) for x in re.search(r"mvc_dtab_blk\[65\]=\{([^}]*)\}", t)[1].split(",")]
    lo = [int(x, 16) for x in re.search(r"mvc_dtab_lo\[\]=\{([^}]*)\}", t)[1].split(",")]
    fs = re.search(r"VF mvc_dtab_f\[\]=\{([^}]*)\}", t)[1].split(",")
    n = int(re.search(r"mvc_dtab_n=(\d+)", t)[1])
    assert len(lo) == len(fs) == n == blk[64], (len(lo), len(fs), n, blk[64])
    assert blk[0] == 0 and all(blk[i] <= blk[i + 1] for i in range(64))
    addrs = []
    for b in range(64):
        for m in range(blk[b], blk[b + 1]):
            a = (b << 16) | lo[m]
            assert fs[m] == "f_%x" % a, (m, hex(a), fs[m])
            addrs.append(a)
    assert addrs == sorted(addrs) and len(set(addrs)) == n
    for b in range(64):
        seg = lo[blk[b]:blk[b + 1]]
        assert seg == sorted(seg), "block %d not sorted" % b

    def find(a):
        """rt.c dtab_find"""
        b, k = a >> 16, a & 0xffff
        if b >= 64:
            return -1
        l, h = blk[b], blk[b + 1] - 1
        while l <= h:
            m = (l + h) >> 1
            v = lo[m]
            if v == k:
                return m
            if v < k:
                l = m + 1
            else:
                h = m - 1
        return -1

    aset = set(addrs)
    bad = 0
    for a in range(0, 0x400000):
        m = find(a)
        if (a in aset) != (m >= 0) or (m >= 0 and fs[m] != "f_%x" % a):
            bad += 1
    for a in list(aset)[::7]:
        for d in (1, 3, 0x400000, 0x1000000, 0x80000000, 0xff000000):
            x = (a + d) & 0xffffffff
            if (find(x) >= 0) != (x in aset):
                bad += 1
    print("entries", n, "bytes", 2 * n + 4 * n + 130, "(was %d)" % (8 * n), "lookup mismatches", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(check(sys.argv[1]))
