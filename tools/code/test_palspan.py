"""Unit tests of the palette mark forms of tools/code/lift68k.py bgdify (lane palon, docs/notes/lanes/84-palon.md): plain call form, movem run marked once, hot site behind the exact range test,
site of both lists (stage map and palette), and the C text of the run mark function checked by an exact model of the same rule.
Needs the lifter environment like test_palstat.py (MVC_DUMPS, MVC_CODE_OUT with cfg_dyn.json, LIFT_CFG=dyn LIFT_NATIVE=1 LIFT_RET=1 LIFT_FAST=a6,a7), and runs with its own site lists.
usage: python -I tools/code/test_palspan.py"""
import os
import pathlib
import sys
import tempfile

tmp = pathlib.Path(tempfile.mkdtemp())
(tmp / "pal.txt").write_text("# paldirty: test\n1000\n1100\n1200\n1300\n")
(tmp / "bgd.txt").write_text("# bgd: test\n1300\n")
(tmp / "hot.txt").write_text("1100\n1200\n")
os.environ.update(LIFT_PAL=str(tmp / "pal.txt"), LIFT_BGD=str(tmp / "bgd.txt"), LIFT_PALHOT=str(tmp / "hot.txt"), LIFT_PALCALL="1", LIFT_PALSPAN="1")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import lift68k as L  # noqa: E402

MOVEM = "{{u32 p=a0;WR16(p,(u16)d0);p+=2;WR16(p,(u16)d1);p+=2;WR16(p,(u16)d2);p+=2;WR16(p,(u16)d3);p+=2;}}"
ONE = "{WR32((a1+(4)),d2);}"


def text(pc, body):
    return "P(0x%xu);%s" % (pc, body)


def conv(pc, body):
    return L.bgdify(text(pc, body))


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    return ok


r = []
# a movem run at a site that is not hot: plain stores, one run mark with the byte count
t = conv(0x1000, MOVEM)
r.append(check("movem run, not hot: one markn of 8 bytes, stores plain", "sat_pald_markn(p0_,8u)" in t and "WRP16" not in t and t.count("WR16(p,") == 4 and "PALD_RNG" not in t))
# the same at a hot site: guarded by the exact range test of the run
t = conv(0x1100, MOVEM)
r.append(check("movem run, hot: range test of the run in front of markn", "if(PALD_RNG(p0_,8u))sat_pald_markn(p0_,8u)" in t))
# a single store at a hot site: WRH, at a plain site: WRP
r.append(check("single store, hot: WRH32", "WRH32(" in conv(0x1200, ONE)))
r.append(check("single store, not hot: WRP32", "WRP32(" in conv(0x1000, ONE)))
# a site of both lists: the stage map mark stays, the palette mark is behind the range test
r.append(check("both lists: WRG32", "WRG32(" in conv(0x1300, ONE)))
# a site in no list is untouched
r.append(check("no list: untouched", conv(0x2000, ONE) == text(0x2000, ONE)))


def mark(lo, a, n):
    """the rule of rt.c sat_pald_markn: the groups (32 bytes) of the 0x1800 byte page that the n bytes at a touch"""
    p = ((a & 0xffffff) - lo) & 0xffffffff
    e = (p + n - 1) & 0xffffffff
    if not (p < 0x1800 or e < 0x1800):
        return set()
    if p >= 0x1800:
        p = 0
    if e >= 0x1800:
        e = 0x17ff
    return set(range(p >> 5, (e >> 5) + 1))


def rng(lo, a, n):
    """the macro PALD_RNG of the lifter header"""
    return (((a & 0xffffff) - lo + (n - 1)) & 0xffffffff) < (0x1800 + (n - 1))


lo = 0x914000
ok = True
for a in list(range(lo - 70, lo + 40, 2)) + list(range(lo + 0x1800 - 70, lo + 0x1800 + 40, 2)) + [0, 0x900000, 0xffffff, 0x80914000]:
    for n in (2, 4, 8, 10, 40):
        brute = {(((x & 0xffffff) - lo) & 0xffffffff) >> 5 for x in range(a, a + n) if ((((x & 0xffffff) - lo)) & 0xffffffff) < 0x1800}
        if mark(lo, a, n) != brute or (rng(lo, a, n) != bool(brute)):
            ok = False
            print("  differs at", hex(a), n, sorted(mark(lo, a, n)), sorted(brute), rng(lo, a, n))
r.append(check("run mark and range test equal a brute force over the page, including runs that straddle the page start and end", ok))
sys.exit(0 if all(r) else 1)
