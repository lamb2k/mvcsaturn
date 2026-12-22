"""test_ovlfn.py DISPATCH_C : the split overlay function table (lane palfit, tools/build/lift_sh2.py, saturn/rt/rt.c ovl_grp) against a direct scan.

Reads mvc_ovl_off (offset of overlay function k), mvc_ovl_gst (first function index of each group, then the count) and mvc_ovl_ng / mvc_ovl_nfn from the dispatch.c a build wrote.
Checks that gst is non-decreasing, starts at 0 and ends at the number of functions, and that a search written like rt.c ovl_grp returns for every function the group g with gst[g] <= k < gst[g + 1]
(empty groups included). Prints the table bytes against the 4 bytes a function it replaces.
usage: python -I tools/build/test_ovlfn.py path/to/dispatch.c"""
import re
import sys


def check(path):
    with open(path, errors="replace") as stream:
        t = stream.read()
    off = [int(x) for x in re.search(r"mvc_ovl_off\[\]=\{([^}]*)\}", t)[1].split(",")]
    gst = [int(x) for x in re.search(r"mvc_ovl_gst\[\]=\{([^}]*)\}", t)[1].split(",")]
    nfn = int(re.search(r"mvc_ovl_nfn=(\d+)", t)[1])
    ng = int(re.search(r"mvc_ovl_ng=(\d+)", t)[1])
    assert len(off) == nfn and len(gst) == ng + 1 and gst[0] == 0 and gst[-1] == nfn, (len(off), nfn, len(gst), ng, gst[-1])
    assert all(gst[i] <= gst[i + 1] for i in range(ng))

    def grp(k):
        lo, hi = 0, ng
        while hi - lo > 1:
            m = (lo + hi) >> 1
            if gst[m] <= k:
                lo = m
            else:
                hi = m
        return lo

    bad = 0
    g = 0
    for k in range(nfn):
        while gst[g + 1] <= k:
            g += 1
        if grp(k) != g:
            bad += 1
    empty = sum(1 for i in range(ng) if gst[i] == gst[i + 1])
    print("functions", nfn, "groups", ng, "empty groups", empty, "bytes", 2 * nfn + 2 * (ng + 1), "(was %d)" % (4 * nfn), "mismatches", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(check(sys.argv[1]))
