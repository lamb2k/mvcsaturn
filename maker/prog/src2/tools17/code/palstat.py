#!/usr/bin/env python
"""palmark lane (RUNTIME 80): which 68000 store instructions can write the CPS palette page, by static analysis of the recovered program.

The palette page is 6 KB inside graphics RAM 0x900000..0x92ffff (CPS-A word 5 selects where). The lifter marks a 32 byte group after a store that can hit it (lift68k.py PALD_MARK). Until now
the marked sites came from a MAME tap over recorded routes, so a store that no route ran was not marked. This tool decides it from the code, with no route: every lifted generic store is
SAFE (its effective address cannot fall in 0x900000..0x92ffff) or not; the lifter marks every store that is not proved SAFE.

Method: forward abstract interpretation of every lifted function over the 68000 instructions (calls, returns and tail jumps joined over the whole program, context free). A register holds
an interval of its 32 bit value, CLEAN (an unknown value that is not a pointer into or near graphics RAM) or TAINTED (any value, may be such a pointer). Pointers into graphics RAM are born
only from literals in the code (immediate, absolute and pc relative operands) and from the program ROM data; every other value is derived. Memory is a set of cell classes (absolute cells,
object fields by displacement, arrays walked through (an)+ and -(an), the stack): a class is TAINTED once the analysis sees a store of a possibly tainted long into it, and a load from a clean
class returns CLEAN. This is a least fixed point over a closed world, not a route census.
Assumptions the argument uses (the same kind as the lifter FAST rule for a6 and a7):
  S1 pointer arithmetic stays inside the region the pointer points into (RAM 0xff0000, I/O, graphics RAM, ROM): a bounded index or displacement never turns a clean pointer into a graphics one;
  S2 a long index register added to an address is a small array offset (under 1 MB);
  S3 the cell classes below do not alias except as modelled (an array walk and a field access of one object are different classes; the stack above the entry frame is one class);
  S4 a callee leaves the stack slots of its caller alone.
They are stated here and in docs/notes/RUNTIME.md section 80; the host build with -DSAT_PALCHECK_ALL (every unmarked store checked at run time) tests them on every host route.

usage: palstat.py report            numbers (needs the lifter environment: MVC_DUMPS, MVC_CODE_OUT, LIFT_CFG=dyn LIFT_NATIVE=1 LIFT_RET=1 LIFT_FAST=a6,a7)
       palstat.py write PREFIX      PREFIX_all.txt (every store not proved safe) and PREFIX_hit.txt (the stores whose address is known to reach graphics RAM), in the LIFT_PAL file format
"""
import array
import collections
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import lift68k as L          # noqa: E402  (the lifter module: decode, function bodies, the store text)

cfg = L.cfg
GLO, GHI = 0x900000, 0x92ffff       # graphics RAM, the window the palette page can stand in
NLO, NHI = 0x8f0000, 0x93ffff       # "near": a pointer here, with a displacement or a word index, can reach graphics RAM
M32 = 0xffffffff
RX_WR = re.compile(r"(?<![A-Za-z_])WR(8|16|32)\(")

# ----------------------------------------------------------------------------------------------------------------------------------------------
# values: a tuple (lo, hi) = the 32 bit register holds x mod 2^32 for some integer lo <= x <= hi; C = clean unknown; None = tainted unknown

C = "C"
THR_HI = [0xff, 0xffff, 0x3fffff, 0x8fffff, 0x92ffff, 0xfeffff, 0xffffff, 0xffffffff]
NEG_LO = [-0x80000000, -0x8000, -0x100, -0x10]
REGIONS = [(0x000000, 0x3fffff), (0x400000, 0x8fffff), (0x900000, 0x92ffff), (0x930000, 0xfeffff), (0xff0000, 0xffffff)]


def vconst(c):
    c &= M32
    return (c, c)


class Ev(tuple):
    """symbolic value of a summary run: the entry value of register k plus an offset in [lo, hi]; fields (k, lo, hi)."""
    __slots__ = ()


class Nv(int):
    """symbolic value of a summary run: an unknown value derived from the entry registers of the mask (bit k = register k)."""
    __slots__ = ()


class Pv(tuple):
    """a pointer loaded from the RAM variable (cell) it names, plus a small offset (assumption S1 keeps the offset out of the value): the array it walks is the one that variable points to; fields (cell,)."""
    __slots__ = ()


def near(v):
    """the value may be a pointer into or near graphics RAM."""
    if v is None:
        return True
    if v is C or type(v) is not tuple:
        return False
    lo, hi = v
    if hi - lo >= WIDE:
        return False                     # wide: data, not a pointer into graphics RAM (assumption S2)
    l = lo & 0xffffff
    h = l + hi - lo
    return (l <= NHI and h >= NLO) or (l - (1 << 24) <= NHI and h - (1 << 24) >= NLO)


WIDE = 0x100000      # an interval of 1 MB or more is not a pointer into one object: data (assumption S2), so it becomes CLEAN unknown


def vnorm(lo, hi):
    if hi - lo >= WIDE:
        return "wide"
    if lo < -(1 << 31) or hi >= 1 << 32:       # keep the integer representation near the unsigned and signed ranges
        lo2 = lo & M32
        hi2 = lo2 + (hi - lo)
        return (lo2, hi2) if hi2 < (1 << 33) else "wide"
    return (lo, hi)


def unk(*vs):
    """result of an operation the analysis does not follow: tainted when an operand is near graphics RAM, else clean; in a summary run it keeps the entry registers it derives from."""
    mask = 0
    for v in vs:
        t = type(v)
        if v is None or (t is tuple and near(v)):
            if v is not None and os.environ.get("PAL_DEBUG3") and not G.off and G.dbg3 < int(os.environ.get("PAL_DEBUG3")):
                G.dbg3 += 1
                r = decode(G.cur)
                print("UNK None from near", [x if x in (None, C) else (hex(x[0]), hex(x[1])) for x in vs], "at", hex(G.cur), r.m, r.raw)
            return None
        if t is Ev:
            mask |= 1 << v[0]
        elif t is Nv:
            mask |= int(v)
    return Nv(mask) if mask else C


def vadd(a, b):
    if a is None or b is None:
        return None
    ta, tb = type(a), type(b)
    if ta is Ev and tb is tuple:
        return mkE(a[0], a[1] + b[0], a[2] + b[1])
    if tb is Ev and ta is tuple:
        return mkE(b[0], b[1] + a[0], b[2] + a[1])
    if ta is Pv and (tb is tuple or tb is C or tb is Nv):
        return a
    if tb is Pv and (ta is tuple or ta is C or ta is Nv):
        return b
    if ta is not tuple or tb is not tuple:
        return unk(a, b)
    r = vnorm(a[0] + b[0], a[1] + b[1])
    return unk(a, b) if r == "wide" else r


def vsub(a, b):
    if a is None or b is None:
        return None
    ta, tb = type(a), type(b)
    if ta is Ev and tb is tuple:
        return mkE(a[0], a[1] - b[1], a[2] - b[0])
    if ta is Pv and (tb is tuple or tb is C or tb is Nv):
        return a
    if ta is not tuple or tb is not tuple:
        return unk(a, b)
    r = vnorm(a[0] - b[1], a[1] - b[0])
    return unk(a, b) if r == "wide" else r


def mkE(k, lo, hi):
    return Ev((k, lo, hi)) if hi - lo < WIDE else Nv(1 << k)


def vjoin(a, b):
    if a == b and type(a) is type(b):
        return a
    if a is None or b is None:
        return None
    ta, tb = type(a), type(b)
    if ta is Ev and tb is Ev and a[0] == b[0]:
        return mkE(a[0], min(a[1], b[1]), max(a[2], b[2]))
    if ta is not tuple or tb is not tuple:
        return unk(a, b)
    lo, hi = min(a[0], b[0]), max(a[1], b[1])
    if hi - lo >= WIDE:
        return unk(a, b)
    h = (lo, hi)
    if near(h) and not near(a) and not near(b):
        return C
    return h


def region_bounds(x):
    hi24 = x & ~0xffffff
    m = x & 0xffffff
    for lo, hi in REGIONS:
        if lo <= m <= hi:
            return hi24 + lo, hi24 + hi
    return None


def vwiden(old, new):
    """new is old joined with more: a bound that grew moves to the end of the memory region the interval starts in (assumption S1)."""
    if type(new) is Ev:
        return Nv(1 << new[0])
    if type(old) is not tuple or type(new) is not tuple:
        return new
    lo, hi = new
    if lo >= 0:
        if hi > old[1]:
            rb = region_bounds(lo)
            if rb is not None:
                hi = rb[1]
            else:
                c = [t for t in THR_HI if t >= hi]
                hi = min(c) if c else 0xffffffff
        if lo < old[0]:
            rb = region_bounds(hi if hi < (1 << 32) else lo)
            lo = rb[0] if rb is not None else 0
    else:
        if lo < old[0]:
            c = [t for t in NEG_LO if t <= lo]
            lo = max(c) if c else -(1 << 31)
        if hi > old[1]:
            c = [t for t in THR_HI if t >= hi]
            hi = min(c) if c else 0xffffffff
    r = vnorm(lo, hi)
    return unk(old, new) if r == "wide" else r


def sext(v, size):
    """the sign extension of a size byte quantity held in the low part of v."""
    if size == 4:
        return v
    bits = 8 * size
    half = 1 << (bits - 1)
    if type(v) is not tuple:
        return (-half, half - 1)
    lo, hi = v
    if hi - lo >= (1 << bits):
        return (-half, half - 1)
    lo2 = ((lo + half) & ((1 << bits) - 1)) - half
    hi2 = lo2 + (hi - lo)
    return (lo2, hi2) if hi2 < half else (-half, half - 1)


def zext(v, size):
    if size == 4:
        return v
    mask = (1 << (8 * size)) - 1
    if type(v) is not tuple:
        return (0, mask)
    lo, hi = v
    if hi - lo >= mask:
        return (0, mask)
    l2 = lo & mask
    h2 = l2 + (hi - lo)
    return (l2, h2) if h2 <= mask else (0, mask)


def vmerge(old, new, size):
    """the 32 bit register after a size byte write of new into its low part: the high part of old stays."""
    if size == 4:
        return new
    mask = (1 << (8 * size)) - 1
    if old is None:
        return None
    if old is C:
        return C
    if type(old) is not tuple:
        return unk(old)
    new = zext(new, size)
    lo = (old[0] & ~mask) + (new[0] if old[0] == old[1] else 0)
    hi = (old[1] & ~mask) + (new[1] if old[0] == old[1] else mask)
    r = vnorm(lo, hi)
    return C if r == "wide" else r


def ea_hits(v, n):
    """a store of n bytes at an address with value v can touch 0x900000..0x92ffff."""
    if v is None:
        return True
    if type(v) is not tuple:
        return False
    lo, hi = v
    if hi - lo >= (1 << 24) - 1:
        return True
    l = lo & 0xffffff
    h = l + (hi - lo)
    wlo, whi = GLO - (n - 1), GHI
    return any(l - off <= whi and h - off >= wlo for off in (0, 1 << 24))


# ----------------------------------------------------------------------------------------------------------------------------------------------
# operands and instructions

RX_REG = re.compile(r"([da])([0-7])$")
RX_IMM = re.compile(r"#(-?)\$([0-9a-f]+)$")
RX_IND = re.compile(r"\(a([0-7])\)$")
RX_POST = re.compile(r"\(a([0-7])\)\+$")
RX_PRE = re.compile(r"-\(a([0-7])\)$")
RX_DISP = re.compile(r"(-?)\$([0-9a-f]+)\(a([0-7])\)$")
RX_IDX = re.compile(r"(?:(-?)\$([0-9a-f]+))?\(a([0-7]),\s*([da])([0-7])\.([wl])\)$")
RX_ABS = re.compile(r"\$([0-9a-f]+)\.([wl])$")
RX_PCD = re.compile(r"\$([0-9a-f]+)\(pc\)$")
RX_PCX = re.compile(r"\$([0-9a-f]+)\(pc,\s*([da])([0-7])\.([wl])\)$")
RX_LBL = re.compile(r"\$([0-9a-f]+)$")
RX_LIST = re.compile(r"[da][0-7](-[da][0-7])?(/[da][0-7](-[da][0-7])?)*$")


def parse_op(t):
    t = t.strip()
    m = RX_REG.match(t)
    if m:
        return ("d" if m[1] == "d" else "a", int(m[2]))
    if t in ("sr", "ccr", "usp"):
        return ("sr", t)
    m = RX_IMM.match(t)
    if m:
        v = int(m[2], 16)
        return ("imm", -v if m[1] else v)
    m = RX_IND.match(t)
    if m:
        return ("ind", int(m[1]), 0)
    m = RX_POST.match(t)
    if m:
        return ("post", int(m[1]))
    m = RX_PRE.match(t)
    if m:
        return ("pre", int(m[1]))
    m = RX_DISP.match(t)
    if m:
        d = int(m[2], 16)
        return ("ind", int(m[3]), -d if m[1] else d)
    m = RX_IDX.match(t)
    if m:
        d = int(m[2], 16) if m[2] else 0
        return ("idx", int(m[3]), -d if m[1] else d, m[4], int(m[5]), m[6])
    m = RX_ABS.match(t)
    if m:
        v = int(m[1], 16)
        if m[2] == "w" and v >= 0x8000:
            v |= 0xff0000
        return ("abs", v)
    m = RX_PCD.match(t)
    if m:
        return ("pcd", int(m[1], 16))
    m = RX_PCX.match(t)
    if m:
        return ("pcx", int(m[1], 16), m[2], int(m[3]), m[4])
    m = RX_LBL.match(t)
    if m:
        return ("lbl", int(m[1], 16))
    return ("bad", t)


def reglist(t):
    out = []
    for part in t.split("/"):
        if "-" in part:
            x, y = part.split("-")
            for n in range(int(x[1]), int(y[1]) + 1):
                out.append((x[0], n))
        else:
            out.append((part[0], int(part[1])))
    return out


class I:
    __slots__ = ("pc", "m", "sz", "ops", "raw", "size")


_dec = {}


def decode(pc):
    r = _dec.get(pc)
    if r is not None:
        return r
    ins = cfg.insn(pc)
    r = I()
    r.pc = pc
    if ins is None:
        r.m, r.sz, r.ops, r.raw, r.size = "??", 0, [], [], 2
        _dec[pc] = r
        return r
    base, _, suf = ins.mnemonic.partition(".")
    r.m = base
    r.sz = {"b": 1, "w": 2, "l": 4}.get(suf, 0)
    r.size = ins.size
    r.raw = L.split_ops(ins.op_str)
    if base == "movem":
        r.ops = [("list", reglist(t)) if RX_LIST.match(t) else parse_op(t) for t in r.raw]
    else:
        r.ops = [parse_op(t) for t in r.raw]
    _dec[pc] = r
    return r


def is_mem(op):
    return op[0] in ("ind", "post", "pre", "idx", "abs", "pcd", "pcx")


# ----------------------------------------------------------------------------------------------------------------------------------------------
# state: registers d0..d7 a0..a4 (13 values), the stack pointer as an offset from the function entry (None: unknown), the stack slots written since the entry {offset: (value, size)}.
# a5 is the constant 0xff8000 (the lifter rule), a6 and a7 point into work RAM (the lifter FAST rule).

A5V = (0xff8000, 0xff8000)
RAMV = (0xff0000, 0xffffff)
NREG = 13
CLEANS = (C,) * NREG


class Glob:
    """facts that hold for the whole program (flow insensitive): which memory classes may hold a pointer into graphics RAM."""

    def __init__(self):
        self.tf_fld = set()      # object field displacements
        self.tf_abs = set()      # absolute cells (address and not 3)
        self.tf_arr = False      # arrays walked through (an)+, -(an), (an), (an,dn) by a pointer of unknown origin: every array
        self.tf_arrk = set()     # the arrays named by the variable their pointer was loaded from (Pv)
        self.tf_stk = False      # stack cells that the slot model could not follow
        self.argt = False        # a tainted long was pushed (a possible stack argument)
        self.changed = False
        self.cur = 0
        self.dbg3 = 0
        self.off = False         # the register probe of written_regs must not taint anything
        self.why = {}

    def taint(self, key):
        if self.off:
            return
        k = key[0]
        self.why.setdefault(key, (len(self.why), self.cur))
        if k == "abs":
            if key[1] not in self.tf_abs:
                self.tf_abs.add(key[1]); self.changed = True
        elif k == "fld":
            if key[1] not in self.tf_fld:
                self.tf_fld.add(key[1]); self.changed = True
        elif k == "arr":
            if key[1] is None:
                if not self.tf_arr:
                    self.tf_arr = True; self.changed = True
            elif key[1] not in self.tf_arrk:
                self.tf_arrk.add(key[1]); self.changed = True

    def tainted(self, key):
        k = key[0]
        if k == "abs":
            return key[1] in self.tf_abs
        if k == "fld":
            return key[1] in self.tf_fld
        if k == "arr":
            return (self.tf_arr or bool(self.tf_arrk)) if key[1] is None else key[1] in self.tf_arrk      # an array named by its variable is only tainted by stores through that variable (assumption S3); an anonymous pointer may read any
        return self.tf_arr


G = Glob()


class St:
    __slots__ = ("r", "sp", "sl")


def thaw(S):
    st = St()
    st.r = list(S[0])
    st.sp = S[1]
    st.sl = dict(S[2])
    return st


def freeze(st):
    return (tuple(st.r), st.sp, tuple(sorted(st.sl.items())) if st.sp is not None else ())


def entry_state(regs):
    return (tuple(regs), 0, ())


def join_state(a, b):
    ra = tuple(vjoin(x, y) for x, y in zip(a[0], b[0]))
    if a[1] != b[1] or a[1] is None:
        return (ra, None, ())
    da, db = dict(a[2]), dict(b[2])
    sl = {}
    for k, (v, s) in da.items():
        if k in db and db[k][1] == s:
            sl[k] = (vjoin(v, db[k][0]), s)
    return (ra, a[1], tuple(sorted(sl.items())))


def widen_state(old, new):
    rg = tuple(vwiden(x, y) if x != y else x for x, y in zip(old[0], new[0]))
    return (rg, new[1], new[2])


def rd(st, k, n):
    if k == "d":
        return st.r[n]
    if n < 5:
        return st.r[8 + n]
    return A5V if n == 5 else RAMV


def setr(st, k, n, v, size=4):
    if k == "d":
        st.r[n] = vmerge(st.r[n], v, size)
    elif n < 5:
        st.r[8 + n] = v
    elif n == 7:
        st.sp = None; st.sl = {}


def step_sp(st, d):
    if st.sp is not None:
        st.sp += d
    else:
        st.sl = {}


def region_of(ea):
    """0 rom, 1 i/o, 2 graphics RAM, 3 unused, 4 work RAM, None when it may be several."""
    if type(ea) is not tuple:
        return None
    lo, hi = ea
    if hi - lo >= (1 << 24) - 1:
        return None
    l = lo & 0xffffff
    h = l + hi - lo
    if h >= (1 << 24):
        return None
    for i, (a, b) in enumerate(REGIONS):
        if a <= l and h <= b:
            return i
    return None


def ea_of(st, op, size):
    """effective address (value) of a memory operand; applies the side effect of (aN)+ and -(aN) on the registers (a7: the stack offset)."""
    k = op[0]
    n = op[1] if k in ("ind", "post", "pre", "idx") else None
    step = 2 if (size == 1 and n == 7) else size
    if k == "ind":
        return vadd(rd(st, "a", n), vconst(op[2]))
    if k == "post":
        v = rd(st, "a", n)
        if n < 5:
            st.r[8 + n] = vadd(v, vconst(step))
        return v
    if k == "pre":
        if n < 5:
            st.r[8 + n] = vsub(st.r[8 + n], vconst(step))
            return st.r[8 + n]
        return RAMV
    if k == "idx":
        ix = rd(st, op[3], op[4])
        ix = sext(ix, 2) if op[5] == "w" else ix
        return vadd(vadd(rd(st, "a", n), vconst(op[2])), ix)
    if k in ("abs", "pcd"):
        return vconst(op[1])
    return C if k == "pcx" else None


def mref(st, op, size):
    """a memory operand reference (kind, key, ea): stack ('stk', offset or None), ROM ('rom', None), other ('mem', class key)."""
    k = op[0]
    if k in ("ind", "post", "pre") and op[1] == 7:
        step = 2 if size == 1 else size
        if k == "ind":
            off = None if st.sp is None else st.sp + op[2]
        elif k == "post":
            off = st.sp
            step_sp(st, step)
        else:
            step_sp(st, -step)
            off = st.sp
        return ("stk", off, RAMV)
    ea = ea_of(st, op, size)
    if k in ("pcd", "pcx"):
        return ("rom", None, ea)
    if k == "abs":
        v = op[1] & 0xffffff
        return ("mem", ("abs", v & ~3) if v >= 0xff0000 else ("io",), ea)
    if k == "ind" and op[1] == 5:
        return ("mem", ("abs", (0xff8000 + op[2]) & 0xfffffc), ea)
    if k == "ind" and op[2] != 0:
        return ("mem", ("fld", op[2]), ea)
    base = rd(st, "a", op[1]) if k in ("ind", "post", "pre", "idx") else None
    return ("mem", ("arr", base[0] if type(base) is Pv else None), ea)


# tainted positions of the program ROM: aligned longs that read as an address in or near graphics RAM
def _rom_taint():
    pos = set()
    for img in (cfg.PR, cfg.OP):
        for off in (0, 2):
            n = ((len(img) - off) // 4) * 4
            w = array.array("I", bytes(img[off: off + n]))
            if sys.byteorder == "little":
                w.byteswap()
            for i, v in enumerate(w):
                if NLO <= (v & 0xffffff) <= NHI and (v >> 24) in (0, 0xff):
                    pos.add(off + 4 * i)
    return sorted(pos)


ROMT = None


def rom_has_taint(lo, hi):
    import bisect
    global ROMT
    if ROMT is None:
        ROMT = _rom_taint()
    i = bisect.bisect_left(ROMT, lo - 3)
    return i < len(ROMT) and ROMT[i] <= hi


def rom_value(ea, size, pcrel):
    img = cfg.OP if pcrel else cfg.PR
    if type(ea) is not tuple:
        return (0, (1 << (8 * size)) - 1) if size < 4 else None if ea is None else C
    lo, hi = ea
    if lo < 0 or hi >= 0x400000:
        lo &= 0x3fffff
        hi = lo + (ea[1] - ea[0])
        if hi >= 0x400000:
            return (0, (1 << (8 * size)) - 1) if size < 4 else C
    if hi - lo <= 0x80:
        vs = [int.from_bytes(img[a:a + size], "big") for a in range(lo, hi + 1) if a + size <= len(img)]
        if vs:
            return (min(vs), max(vs)) if size < 4 else vjoin_all([vconst(v) for v in vs])
    if size < 4:
        return (0, (1 << (8 * size)) - 1)
    if hi - lo > 0x1000:       # a bulk read of ROM data (graphics, tables of tables): not a pointer table (assumption S2)
        return C
    return None if rom_has_taint(lo, hi + 3) else C


def vjoin_all(vs):
    r = vs[0]
    for v in vs[1:]:
        r = vjoin(r, v)
    return r


def stk_unknown(off):
    """the value of a stack cell the slot model does not hold: a caller's argument (offset 4 or more above the entry frame) is tainted when a tainted long was pushed for a call, any other cell only when a tainted long was pushed with an unknown stack pointer."""
    if G.tf_stk:
        return None
    if off is not None and off >= 4 and G.argt:
        return None
    return C


def mread(st, ref, size):
    """value read from a referenced memory operand (zero extended below long)."""
    kind, key, ea = ref
    if kind == "stk":
        if key is not None and key in st.sl and st.sl[key][1] == size:
            return st.sl[key][0]
        if size < 4:
            return (0, (1 << (8 * size)) - 1)
        return stk_unknown(key)
    if kind == "rom":
        return rom_value(ea, size, True)
    reg = region_of(ea)
    if reg == 0:
        return rom_value(ea, size, False)
    if size < 4:
        return (0, (1 << (8 * size)) - 1)
    if reg in (1, 2, 3):
        return C
    if key[0] == "io":
        return C
    if G.tainted(key):
        return None
    return Pv((key[1],)) if key[0] == "abs" and size == 4 else C


def mwrite(st, ref, size, val, ctx, pc, movem=False):
    """store val into a referenced memory operand: stack slot or class taint, and the effective address for the verdict."""
    kind, key, ea = ref
    if kind == "stk":
        if ctx is not None:
            ctx.append((RAMV, size))
        if key is not None and st.sp is not None:
            st.sl[key] = (val, size)
            # a wider or narrower store over a slot of another size drops it
            for o in [o for o in st.sl if o != key and key < o + st.sl[o][1] and o < key + size]:
                del st.sl[o]
        elif size == 4 and near(val) and not G.tf_stk and not G.off:
            G.tf_stk = True; G.changed = True; G.why.setdefault("stk", (len(G.why), G.cur))
        return
    if ctx is not None:
        ctx.append((ea, size))
    if kind == "rom":
        return
    if size == 4 and near(val) and key[0] != "io" and ea is not None:       # a store through a pointer that may be a graphics pointer writes graphics RAM (assumption S6): it taints no class
        reg = region_of(ea)
        if reg is None or reg == 4:
            if os.environ.get("PAL_DEBUG") and not G.off and not G.tainted(key) and (len(G.why) < int(os.environ.get("PAL_DEBUG")) or key[0] == "arr"):
                print("TAINT", key, "at", hex(pc), "val", val, "ea", ea, "regs", [x if x in (None, C) else (hex(x[0]), hex(x[1])) for x in st.r])
            G.taint(key)


def src_val(st, op, size):
    k = op[0]
    if k == "imm":
        return vconst(op[1] & ((1 << (8 * size)) - 1)) if size < 4 else vconst(op[1])
    if k in ("d", "a"):
        v = rd(st, k, op[1])
        return zext(v, size) if size < 4 else v
    if k == "sr":
        return C if size == 4 else (0, (1 << (8 * size)) - 1)
    if k == "lbl" or k == "bad":
        return None
    return mread(st, mref(st, op, size), size)


NOWRITE = {"cmp", "cmpa", "cmpi", "cmpm", "tst", "btst", "chk", "nop", "trapv", "jmp", "jsr", "bsr", "bra", "rts", "rte", "rtr", "stop", "reset", "illegal", "trap"}
for _c in ("eq", "ne", "cc", "cs", "hi", "ls", "pl", "mi", "ge", "lt", "gt", "le", "vc", "vs", "hs", "lo"):
    NOWRITE.add("b" + _c)
SCC = {"s" + c for c in ("t", "f", "hi", "ls", "cc", "cs", "ne", "eq", "vc", "vs", "pl", "mi", "ge", "lt", "gt", "le", "hs", "lo")}
ARITH = {"add", "sub", "addi", "subi", "addq", "subq", "adda", "suba", "and", "or", "eor", "andi", "ori", "eori", "addx", "subx", "abcd", "sbcd"}
CANON = [("d", i) for i in range(8)] + [("a", i) for i in range(8)]


def canon_list(lst):
    s = set(lst)
    return [x for x in CANON if x in s]


def step(r, S, ctx):
    """One instruction on state S. Returns the new state. ctx collects the memory writes (effective address, bytes) for the store verdict; None: not collected."""
    m, sz, ops = r.m, r.sz, r.ops
    st = thaw(S)
    n = len(ops)
    if any(o[0] == "bad" for o in ops) or m in ("dc", "??"):
        st.r = [None] * NREG
        st.sp = None
        st.sl = {}
        if ctx is not None:
            ctx.append((None, 4))
        return freeze(st)
    if m in NOWRITE:
        if m in ("cmpm", "cmp", "cmpa", "cmpi", "tst", "btst", "chk"):
            for o in ops:
                if is_mem(o):
                    src_val(st, o, sz or 2)
        return freeze(st)
    size = sz or 2
    if m in ("move", "movea") and n == 2:
        s, d = ops
        if d[0] == "a" or m == "movea":
            v = src_val(st, s, size)
            if size == 2:
                v = sext(v, 2)
            if d[1] == 7:
                st.sp = None; st.sl = {}
            else:
                setr(st, "a", d[1], v)
            return freeze(st)
        v = src_val(st, s, size)
        if d[0] == "d":
            setr(st, "d", d[1], v, size)
        elif is_mem(d):
            mwrite(st, mref(st, d, size), size, v, ctx, r.pc)
        return freeze(st)
    if m == "moveq":
        c = ops[0][1] & 0xff
        setr(st, "d", ops[1][1], vconst(c - 256 if c >= 128 else c))
        return freeze(st)
    if m == "lea":
        d = ops[1]
        s = ops[0]
        if d[1] == 7:
            if s[0] == "ind" and s[1] == 7 and st.sp is not None:
                st.sp += s[2]
            else:
                st.sp = None; st.sl = {}
            return freeze(st)
        ea = ea_of(st, s, 4)
        setr(st, "a", d[1], ea)
        return freeze(st)
    if m == "pea":
        ea = ea_of(st, ops[0], 4)
        mwrite(st, mref(st, ("pre", 7), 4), 4, ea, None, r.pc)
        return freeze(st)
    if m in ("clr", "neg", "negx", "not", "tas", "nbcd") or m in SCC:
        d = ops[0]
        size = 1 if (m in SCC or m in ("tas", "nbcd")) else (sz or 2)
        if d[0] == "d":
            v = vconst(0) if m == "clr" else (vsub(vconst(0), st.r[d[1]]) if (m == "neg" and size == 4) else unk(st.r[d[1]]))
            setr(st, "d", d[1], v, size)
        elif is_mem(d):
            ref = mref(st, d, size)
            old = mread(st, ref, size) if m != "clr" else C
            mwrite(st, ref, size, vconst(0) if m == "clr" else unk(old), ctx, r.pc)
        return freeze(st)
    if m in ARITH and n == 2:
        s, d = ops
        if m in ("adda", "suba") and size == 2:
            sv = sext(src_val(st, s, 2), 2)
        else:
            sv = src_val(st, s, size)
        if d[0] == "a":
            if d[1] == 7:                         # stack pointer arithmetic
                if st.sp is not None and sv is not None and type(sv) is tuple and sv[0] == sv[1] and m in ("addq", "subq", "addi", "subi", "adda", "suba", "add", "sub"):
                    c = sv[0] if sv[0] < (1 << 31) else sv[0] - (1 << 32)
                    st.sp += c if m in ("addq", "addi", "adda", "add") else -c
                else:
                    st.sp = None; st.sl = {}
            elif m in ("adda", "suba", "addq", "subq", "add", "sub", "addi", "subi") and size != 1:
                if m in ("add", "sub", "addi", "subi") and size == 2:
                    sv = sext(sv, 2)
                if d[1] < 5:
                    st.r[8 + d[1]] = (vadd if m in ("adda", "addq", "add", "addi") else vsub)(rd(st, "a", d[1]), sv)
            else:
                setr(st, "a", d[1], unk(rd(st, "a", d[1]), sv))
            return freeze(st)
        if d[0] == "d":
            old = st.r[d[1]]
            if m in ("add", "addi", "addq") and size == 4:
                v = vadd(old, sv)
            elif m in ("sub", "subi", "subq") and size == 4:
                v = vsub(old, sv)
            elif m in ("and", "andi") and type(sv) is tuple and type(old) is tuple and sv[0] >= 0 and old[0] >= 0:
                v = (0, min(sv[1], old[1]))
                if v[1] >= WIDE:
                    v = unk(old, sv)
            elif m in ("and", "andi") and type(sv) is tuple and sv[0] == sv[1] and sv[0] >= 0:
                v = (0, sv[0]) if sv[0] < WIDE else unk(old)
            elif m in ("or", "ori") and type(sv) is tuple and type(old) is tuple and sv[0] >= 0 and old[0] >= 0 and size == 4:
                v = vnorm(max(old[0], sv[0]), old[1] + sv[1])
                v = unk(old, sv) if v == "wide" else v
            else:
                v = unk(old, sv)
            setr(st, "d", d[1], v, size)
            return freeze(st)
        if is_mem(d):
            ref = mref(st, d, size)
            old = mread(st, ref, size)
            mwrite(st, ref, size, unk(old, sv), ctx, r.pc)
        return freeze(st)
    if m in ("asl", "asr", "lsl", "lsr", "rol", "ror", "roxl", "roxr"):
        if n == 2:
            c, d = ops
            if d[0] == "d":
                old = st.r[d[1]]
                v = unk(old)
                if c[0] == "imm" and size == 4 and type(old) is tuple:
                    cnt = c[1] or 8
                    if m in ("lsl", "asl"):
                        v = vnorm(old[0] << cnt, old[1] << cnt)
                        v = unk(old) if v == "wide" else v
                    elif m == "lsr":
                        v = (old[0] >> cnt, old[1] >> cnt) if old[0] >= 0 else (0, M32 >> cnt)
                setr(st, "d", d[1], v, size)
        elif n == 1 and is_mem(ops[0]):
            ref = mref(st, ops[0], 2)
            mwrite(st, ref, 2, unk(mread(st, ref, 2)), ctx, r.pc)
        return freeze(st)
    if m == "ext":
        d = ops[0][1]
        st.r[d] = vmerge(st.r[d], None, 2) if sz == 2 else (-0x8000, 0x7fff)
        return freeze(st)
    if m == "swap":
        d = ops[0][1]
        o = st.r[d]
        st.r[d] = vconst(((o[0] << 16) | (o[0] >> 16)) & M32) if type(o) is tuple and o[0] == o[1] else unk(o)
        return freeze(st)
    if m == "exg":
        a, b = ops
        va, vb = rd(st, a[0], a[1]), rd(st, b[0], b[1])
        setr(st, a[0], a[1], vb)
        setr(st, b[0], b[1], va)
        return freeze(st)
    if m in ("mulu", "muls", "divu", "divs"):
        d = ops[1]
        sv = src_val(st, ops[0], 2)
        if m in ("mulu", "muls") and d[0] == "d":
            dv = zext(st.r[d[1]], 2) if m == "mulu" else sext(st.r[d[1]], 2)
            sv = zext(sv, 2) if m == "mulu" else sext(sv, 2)
            cs = [dv[0] * sv[0], dv[0] * sv[1], dv[1] * sv[0], dv[1] * sv[1]]
            r2 = vnorm(min(cs), max(cs))
            st.r[d[1]] = C if r2 == "wide" else r2
        elif d[0] == "d":
            st.r[d[1]] = unk(st.r[d[1]], sv)
        return freeze(st)
    if m in ("bset", "bclr", "bchg"):
        d = ops[1]
        if is_mem(d):
            ref = mref(st, d, 1)
            mwrite(st, ref, 1, unk(mread(st, ref, 1)), ctx, r.pc)
        elif d[0] == "d":
            st.r[d[1]] = unk(st.r[d[1]])
        return freeze(st)
    if m == "movem":
        if n == 2 and ops[0][0] == "list":          # store registers: memory image low to high is d0..d7 a0..a7
            lst = canon_list(ops[0][1])
            d = ops[1]
            if d[0] == "pre" and d[1] == 7:
                step_sp(st, -size * len(lst))
                for i, (k, rn) in enumerate(lst):
                    off = None if st.sp is None else st.sp + i * size
                    mwrite(st, ("stk", off, RAMV), size, rd(st, k, rn), ctx, r.pc, movem=True)
                return freeze(st)
            if d[0] == "pre":
                base = rd(st, "a", d[1])
                lo = vsub(base, vconst(size * len(lst)))
                if d[1] < 5:
                    st.r[8 + d[1]] = lo
                if ctx is not None:
                    ctx.append((vjoin(lo, base) if type(lo) is tuple and type(base) is tuple else lo, size * len(lst)))
                for k, rn in lst:
                    if size == 4 and near(rd(st, k, rn)) and lo is not None:
                        reg = region_of(lo)
                        if reg is None or reg == 4:
                            G.taint(("arr", None))
                return freeze(st)
            ref = mref(st, d, size)
            ea = ref[2]
            if ctx is not None:
                ctx.append((vjoin(ea, vadd(ea, vconst(size * len(lst)))) if type(ea) is tuple else ea, size * len(lst)))
            if ref[0] == "stk":
                for i, (k, rn) in enumerate(lst):
                    mwrite(st, ("stk", None if ref[1] is None else ref[1] + i * size, RAMV), size, rd(st, k, rn), ctx, r.pc, movem=True)
            else:
                for i, (k, rn) in enumerate(lst):
                    v = rd(st, k, rn)
                    if size == 4 and near(v) and ea is not None:
                        reg = region_of(ea)
                        if reg is None or reg == 4:
                            key = ref[1]
                            if key[0] == "fld":
                                G.taint(("fld", key[1] + i * size))
                            else:
                                G.taint(key)
                if d[0] == "post" and d[1] < 5:
                    st.r[8 + d[1]] = vadd(rd(st, "a", d[1]), vconst(size * len(lst) - size))
            return freeze(st)
        if n == 2 and ops[1][0] == "list":          # load registers
            s = ops[0]
            lst = canon_list(ops[1][1])
            if s[0] == "post" and s[1] == 7:
                for i, (k, rn) in enumerate(lst):
                    off = None if st.sp is None else st.sp + i * size
                    if off is not None and off in st.sl and st.sl[off][1] == size:
                        v = st.sl[off][0]
                    else:
                        v = (-0x8000, 0x7fff) if size == 2 else stk_unknown(off)
                    if size == 2:
                        v = sext(v if type(v) is tuple else None, 2)
                    if k == "d":
                        st.r[rn] = v
                    elif rn < 5:
                        st.r[8 + rn] = v
                step_sp(st, size * len(lst))
                return freeze(st)
            ref = mref(st, ("ind", s[1], 0) if (s[0] == "post" and s[1] != 7) else s, size)
            for i, (k, rn) in enumerate(lst):
                if ref[0] == "stk":
                    off = None if ref[1] is None else ref[1] + i * size
                    v = st.sl[off][0] if (off is not None and off in st.sl and st.sl[off][1] == size) else stk_unknown(off)
                elif ref[0] == "mem" and ref[1][0] == "fld":
                    v = mread(st, ("mem", ("fld", ref[1][1] + i * size), ref[2]), size)
                else:
                    v = mread(st, ref, size)
                if size == 2:
                    v = sext(None, 2)
                if k == "d":
                    st.r[rn] = v
                elif rn < 5:
                    st.r[8 + rn] = v
            if s[0] == "post" and s[1] < 5:
                st.r[8 + s[1]] = vadd(st.r[8 + s[1]], vconst(size * len(lst)))
            return freeze(st)
        st.r = [None] * NREG
        return freeze(st)
    if m == "movep":
        if ops[0][0] == "d":
            ea = ea_of(st, ops[1], 2)
            if ctx is not None:
                ctx.append((vjoin(ea, vadd(ea, vconst(6))) if type(ea) is tuple else ea, 8))
        elif ops[1][0] == "d":
            st.r[ops[1][1]] = C
        return freeze(st)
    if m == "link":
        if ops[0][0] == "a" and ops[0][1] < 5:
            st.r[8 + ops[0][1]] = RAMV
        if st.sp is not None and ops[1][0] == "imm":
            c = ops[1][1]
            c = c - (1 << 16) if c >= 0x8000 else c
            st.sp += -4 + c
        else:
            st.sp = None; st.sl = {}
        return freeze(st)
    if m == "unlk":
        if ops[0][0] == "a" and ops[0][1] < 5:
            st.r[8 + ops[0][1]] = C
        st.sp = None; st.sl = {}
        return freeze(st)
    if m.startswith("db"):
        d = ops[0][1]
        st.r[d] = vmerge(st.r[d], None, 2)
        return freeze(st)
    # anything else: the destination register becomes unknown and a memory destination is a store
    for o in ops:
        if is_mem(o):
            mref(st, o, size)
    if n:
        d = ops[-1]
        if d[0] == "d":
            st.r[d[1]] = unk(st.r[d[1]])
        elif d[0] == "a" and d[1] < 5:
            st.r[8 + d[1]] = C
        elif is_mem(d):
            if ctx is not None:
                ctx.append((None, 4))
    return freeze(st)


# ----------------------------------------------------------------------------------------------------------------------------------------------
# functions, calls, the whole program fixed point

RX_DIRECT = re.compile(r"\$[0-9a-f]+(\.[lw]|\(pc\))?$")
RX_TBL = re.compile(r"\$([0-9a-f]+)\(pc,")
KNOWN_TABLES = set()
UIND = set()
PROBE = (tuple(vconst(0x7a000000 + 0x1010101 * i) for i in range(NREG)), 0, ())


def call_target(ins):
    t = ins.op_str.strip()
    return cfg.hexval(t) if RX_DIRECT.match(t) else None


IND_RESOLVED = {}


def call_targets(ins, pc=None):
    """targets of a jsr / bsr: [addr] for a direct call, the table targets of a pc relative jump table call or of a computed call the code map resolved to a table of code pointers, None when computed."""
    t = call_target(ins)
    if t is not None:
        return [t]
    m = RX_TBL.search(ins.op_str)
    if m and int(m[1], 16) in L.TABLES:
        KNOWN_TABLES.add(int(m[1], 16))
        return list(L.TABLES[int(m[1], 16)])
    if pc is not None:
        r = L.indirect_targets(pc, ins)
        if r:
            IND_RESOLVED[pc] = list(r)
            return list(r)
    return None


def written_regs(r):
    if r.m in ("jsr", "bsr", "trap", "jmp"):
        return set()
    G.off = True
    try:
        S2 = step(r, PROBE, None)
    finally:
        G.off = False
    return {i for i in range(NREG) if S2[0][i] != PROBE[0][i]}


class Func:
    pass


FN = {}


def load_funcs():
    for f in sorted(L.FUNCS - L.NATIVE):
        body, labels = L.collect(f)
        if f not in body:
            continue
        o = Func()
        o.entry, o.body, o.order = f, body, sorted(body)
        o.callees, o.tails, o.indirect, o.mod = set(), set(), False, set()
        for pc in o.order:
            ins = body[pc]
            r = decode(pc)
            m = r.m
            if m in ("jsr", "bsr"):
                ts = call_targets(ins, pc)
                if ts is None:
                    o.indirect = True
                else:
                    o.callees |= set(ts)
            elif m == "trap":
                o.indirect = True
            else:
                o.mod |= written_regs(r)
            if m == "jmp":
                t = call_target(ins)
                if t is not None:
                    o.tails.add(t)
                elif RX_TBL.search(ins.op_str) and int(RX_TBL.search(ins.op_str)[1], 16) in L.TABLES:
                    KNOWN_TABLES.add(int(RX_TBL.search(ins.op_str)[1], 16))
                else:
                    rr = L.indirect_targets(pc, ins)
                    if rr:
                        IND_RESOLVED[pc] = list(rr)
                        o.tails |= set(rr)
                    else:
                        o.indirect = True
            for s in L.succ_of(pc, ins):
                if s is not None and s not in body:
                    o.tails.add(s)
        FN[f] = o
    # shared tails: code that two or more functions run is a function of its own for the lifter (split_shared) and the lifted caller ends in a tail call. For the analysis the tail is part of the
    # caller: its body is added to the body of the function that jumps (or falls) into it, so the stack frame and the registers of the caller are the state in the tail.
    split = L.FUNCS - L.BASE_FUNCS
    cache = {}

    def tbody(t):
        if t not in cache:
            cache[t] = L.collect(t)[0] if t in L.SEEN else {}
        return cache[t]

    def take(t, used):
        """a tail target is part of the caller when it is a shared tail or small (the epilogue of the caller: it pops what the caller pushed)."""
        b = tbody(t)
        return bool(b) and (t in split or (t in FN and len(b) <= 48)) and used + len(b) <= 400

    for o in FN.values():
        body = dict(o.body)
        work = [t for t in o.tails if t not in body]
        while work:
            t = work.pop()
            if t in body or not take(t, len(body) - len(o.body)):
                continue
            b = tbody(t)
            for pc, ins in b.items():
                body.setdefault(pc, ins)
            for pc, ins in b.items():
                for s_ in L.succ_of(pc, ins):
                    if s_ is not None and s_ not in body:
                        work.append(s_)
        o.body2 = body


def reg_index(k, n):
    return n if k == "d" else (8 + n if n < 5 else None)


def saved_regs(o):
    """registers a function saves with a first instruction movem to -(a7) and restores with the same movem before every rts (nothing else leaves it): they come back unchanged."""
    body, order = o.body, o.order
    first = decode(o.entry)
    if first.m != "movem" or len(first.ops) != 2 or first.ops[0][0] != "list" or first.ops[1] != ("pre", 7):
        return set()
    lst = first.ops[0][1]
    if o.tails or o.indirect:
        return set()
    for pc in order:
        r = decode(pc)
        if r.m == "rts":
            p = None
            for sz in (2, 4, 6, 8, 10):
                q = pc - sz
                if q in body and q + body[q].size == pc:
                    p = decode(q)
                    break
            if p is None or p.m != "movem" or len(p.ops) != 2 or p.ops[1][0] != "list" or p.ops[0] != ("post", 7) or p.ops[1][1] != lst or p.sz != first.sz:
                return set()
        elif r.m in ("rte", "rtr"):
            return set()
    return {reg_index(k, n) for k, n in lst if reg_index(k, n) is not None}


def unknown_entries():
    """function entries that something other than a visible direct call or a pc relative table can reach: roots of the code map, targets of other tables, data words and code immediates."""
    U = set()
    for fname in ("dynroots.txt", "roots_auto.txt"):
        p = cfg.OUT / fname
        if p.exists():
            U |= {int(x, 16) for x in p.read_text().split()}
    U |= set(cfg.vectors())
    for k, t in L.TABLES.items():
        if k not in KNOWN_TABLES:
            U |= set(t)
    q = pathlib.Path(__file__).parent / "roots_manual.txt"
    if q.exists():
        for l in q.read_text().splitlines():
            if l.strip() and not l.startswith("#"):
                U.add(int(l.split()[0], 16))
    fs = set(FN)
    UI = set()          # entries a computed call can reach: formed in code (immediate, lea pc) or listed in a ROM table of code pointers (two or more in a row)
    for img in (cfg.PR, cfg.OP):
        for off in (0, 2):
            n = ((len(img) - off) // 4) * 4
            w = array.array("I", bytes(img[off: off + n]))
            if sys.byteorder == "little":
                w.byteswap()
            U |= fs & set(w)
            run = []
            for v in w:
                if v in fs:
                    run.append(v)
                else:
                    if len(run) >= 2:
                        UI.update(run)
                    run = []
            if len(run) >= 2:
                UI.update(run)
    for pc in L.SEEN:
        r = decode(pc)
        if r.m in ("jsr", "bsr", "jmp", "bra") or r.m.startswith("b") or r.m.startswith("db"):
            continue
        for op in r.ops:
            if op[0] == "imm" and op[1] in fs:
                U.add(op[1]); UI.add(op[1])
            elif op[0] in ("abs", "pcd") and op[1] in fs:
                U.add(op[1]); UI.add(op[1])
    for k, t in L.TABLES.items():
        if k not in KNOWN_TABLES:
            UI |= set(t)
    global UIND
    UIND = UI & fs
    return U & fs


def prepare():
    load_funcs()
    callers = collections.defaultdict(set)
    for o in FN.values():
        for t in o.callees | o.tails:
            callers[t].add(o.entry)
    U = unknown_entries()
    for f in FN:
        if not callers[f]:
            U.add(f)
    for o in FN.values():
        o.saved = saved_regs(o)
        o.tmod = set(range(NREG)) if o.indirect else set(o.mod) - o.saved
    changed = True
    while changed:
        changed = False
        for o in FN.values():
            new = set(range(NREG)) if o.indirect else set(o.mod)
            for t in o.callees | o.tails:
                c = FN.get(t)
                new |= set(range(NREG)) if c is None else c.tmod
            new -= o.saved
            if new != o.tmod:
                o.tmod = new
                changed = True
    return U, callers


S5 = os.environ.get("PAL_S5", "1") == "1"      # assumption S5: the registers a function entered through a computed call or from outside holds are not pointers into graphics RAM (a callback gets its graphics pointers from memory or literals); PAL_S5=0 joins the registers of every computed call site into every such entry
DEBUGFN = int(os.environ["PAL_TRACEFN"], 16) if os.environ.get("PAL_TRACEFN") else None


class Facts:
    def __init__(self, U):
        self.U = U
        self.E = {f: None for f in FN}           # entry registers (tuple) or None: not reached yet
        self.SUM = {}                            # summary: the registers at the returns of the function, in terms of its entry registers (Ev, Nv) and constants
        self.IND = None                          # registers at indirect calls, jumps and traps (flow into every unknown entry)
        self.visits = collections.Counter()
        self.dbg = 0


SYM_ENTRY = tuple(mkE(k, 0, 0) for k in range(NREG))


def join_regs(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return tuple(vjoin(x, y) for x, y in zip(a, b))


def widen_regs(old, new):
    return tuple(vwiden(x, y) if x != y else x for x, y in zip(old, new))


def subst(v, regs):
    """a summary value for a caller whose registers are regs."""
    t = type(v)
    if t is Ev:
        k, lo, hi = v
        return regs[k] if lo == 0 and hi == 0 else vadd(regs[k], (lo, hi))
    if t is Nv:
        return unk(*[regs[k] for k in range(NREG) if (int(v) >> k) & 1])
    return v


def apply_sum(summ, regs):
    if summ is None:
        return regs                          # not summarised yet or never returns: the registers stay
    return tuple(subst(v, regs) for v in summ)


def analyze(F, f, symbolic, collect_final=False):
    """dataflow of one function. symbolic: from the entry registers as symbols (summary run, no facts recorded); else from the joined entry registers.
    Returns (calls: entry flows into callees, tails, return registers, indirect site registers, final)."""
    o = FN[f]
    body = o.body2
    IN = {f: entry_state(SYM_ENTRY if symbolic else F.E[f])}
    visits = collections.Counter()
    work = collections.deque([f])
    inq = {f}
    calls, tails = [], []
    ret = None
    ind = None
    final = {} if collect_final else None
    G.off = symbolic
    while work:
        pc = work.popleft()
        inq.discard(pc)
        S = IN[pc]
        visits[pc] += 1
        ins = body[pc]
        r = decode(pc)
        m = r.m
        G.cur = pc
        nxt = pc + ins.size
        outs = []
        if pc in UNH:
            continue
        if DEBUGFN is not None and f == DEBUGFN and not symbolic:
            print("TRACE %x %s %s" % (pc, m, r.raw), " ".join(("T" if x is None else "C" if x is C else ("E%d" % x[0] if type(x) is Ev else "N%x" % int(x) if type(x) is Nv else "P%x" % x[0] if type(x) is Pv else "[%x,%x]" % x)) for x in S[0]), flush=True)
        if m in ("jsr", "bsr"):
            ts = call_targets(ins, pc)
            if not symbolic and not G.argt and S[1] is not None:
                for off, (v, sz) in S[2]:
                    if sz == 4 and S[1] <= off < S[1] + 16 and near(v):
                        G.argt = True; G.changed = True; G.why.setdefault("argt", (len(G.why), pc))
                        break
            if ts is None:
                if not symbolic:
                    ind = join_regs(ind, S[0])
                outs_regs = apply_sum(F.SUMU, S[0])
            else:
                outs_regs = None
                for t in ts:
                    if not symbolic:
                        calls.append((t, S[0]))
                    c = apply_sum(F.SUM.get(t) if t in FN else F.SUMU, S[0])
                    outs_regs = join_regs(outs_regs, c)
            outs = [(nxt, (outs_regs, S[1], S[2]))]
        elif m == "trap":
            if not symbolic:
                ind = join_regs(ind, S[0])
            outs = [(nxt, (tuple(vjoin(x, C) for x in S[0]), S[1], S[2]))]
        elif m in ("rts", "rte", "rtr"):
            ret = join_regs(ret, S[0])
        else:
            ctx = [] if collect_final else None
            S2 = step(r, S, ctx)
            if collect_final and ctx:
                final[pc] = ctx
            if m == "jmp":
                t = call_target(ins)
                if t is not None:
                    tails.append((t, S2[0]))
                elif not (RX_TBL.search(ins.op_str) and int(RX_TBL.search(ins.op_str)[1], 16) in L.TABLES):
                    rr = IND_RESOLVED.get(pc)
                    if rr:
                        for t in rr:
                            tails.append((t, S2[0]))
                    else:
                        if not symbolic:
                            ind = join_regs(ind, S2[0])
                        ret = join_regs(ret, apply_sum(F.SUMU, S2[0]))
            for s in L.succ_of(pc, ins):
                if s is None:
                    continue
                if s in body:
                    outs.append((s, S2))
                else:
                    tails.append((s, S2[0]))
        for s, S2 in outs:
            if s not in body:
                tails.append((s, S2[0]))
                continue
            old = IN.get(s)
            if old is None:
                IN[s] = S2
            else:
                j = join_state(old, S2)
                if j == old:
                    continue
                if visits[s] > 2:
                    j = widen_state(old, j)
                    if j == old:
                        continue
                IN[s] = j
            if s not in inq:
                work.append(s)
                inq.add(s)
    G.off = False
    # tail transfers return what the target returns, for the registers at the transfer
    for t, regs in tails:
        c = apply_sum(F.SUM.get(t) if t in FN else F.SUMU, regs)
        ret = join_regs(ret, c)
    return calls, tails, ret, ind, final


def compute_summaries(F, callers):
    """summary of every function (what its registers hold at the returns, in terms of the entry registers), by a worklist to a fixed point."""
    work = collections.deque(sorted(FN))
    inq = set(work)
    n = 0
    changes = collections.Counter()
    while work:
        f = work.popleft()
        inq.discard(f)
        n += 1
        _, _, ret, _, _ = analyze(F, f, True)
        if ret is None:
            continue
        old = F.SUM.get(f)
        new = ret if old is None else join_regs(old, ret)
        if new == old:
            continue
        changes[f] += 1
        if changes[f] > 3 and old is not None:
            new = widen_regs(old, new)
            if new == old:
                continue
        F.SUM[f] = new
        for c in callers[f]:
            if c not in inq:
                work.append(c); inq.add(c)
        if f in UIND:
            u = join_regs(F.SUMU, new)
            if u != F.SUMU:
                F.SUMU = u
                for c in FN:
                    if FN[c].indirect and c not in inq:
                        work.append(c); inq.add(c)
    return n


def solve(U, callers, verbose=True):
    F = Facts(U)
    F.SUMU = None
    for f in U:
        F.E[f] = CLEANS
    rounds = 0
    while True:
        rounds += 1
        ns = compute_summaries(F, callers)
        work = collections.deque(sorted(f for f in F.E if F.E[f] is not None))
        inq = set(work)
        nan = 0
        while work:
            f = work.popleft()
            inq.discard(f)
            if F.E[f] is None:
                continue
            nan += 1
            calls, tails, ret, ind, _ = analyze(F, f, False)
            for t, regs in calls + tails:
                if t not in FN or t in U:
                    continue
                old = F.E[t]
                if os.environ.get("PAL_DEBUG2") and old is not None and any(near(regs[i]) and not near(old[i]) for i in range(NREG)) and F.dbg < int(os.environ.get("PAL_DEBUG2")):
                    F.dbg += 1
                    print("NEARFLOW into", hex(t), "from fn", hex(f), "regs", [(i, regs[i] if regs[i] in (None, C) else (hex(regs[i][0]), hex(regs[i][1]))) for i in range(NREG) if near(regs[i]) and not near(old[i])])
                if old is None:
                    F.E[t] = regs
                else:
                    j = join_regs(old, regs)
                    if j == old:
                        continue
                    F.visits[t] += 1
                    if F.visits[t] > 2:
                        j = widen_regs(old, j)
                        if j == old:
                            continue
                    F.E[t] = j
                if t not in inq:
                    work.append(t); inq.add(t)
            if ind is not None and not S5:
                new = join_regs(F.IND, ind)
                if new != F.IND:
                    if os.environ.get("PAL_DEBUG") and F.dbg < 12:
                        F.dbg += 1
                        print("IND grows from function", hex(f), "near regs", [i for i in range(NREG) if near(ind[i])], "now near", [i for i in range(NREG) if near(new[i])])
                    F.IND = new
                    for u in U:
                        e = join_regs(F.E[u], new)
                        if e != F.E[u]:
                            F.E[u] = e
                            if u not in inq:
                                work.append(u); inq.add(u)
        if verbose:
            print("round", rounds, "summary analyses", ns, "entry analyses", nan, "taint classes: fields", len(G.tf_fld), "abs", len(G.tf_abs), "arr", G.tf_arr, len(G.tf_arrk), "stk", G.tf_stk, "argt", G.argt, flush=True)
        if G.changed and rounds >= int(os.environ.get("PAL_MAXROUNDS", "99")):
            break
        if G.changed:
            G.changed = False
            continue
        break
    return F


UNH = set()


def lifter_store_sites():
    """the pcs the lifter emits generic stores for (the text of the lifted functions after the FAST rule), with their function; fills UNH: the pcs it cannot lift (UNHANDLED, a fatal at run time)."""
    cc = L.cc_return_set()
    out = {}
    for a in sorted(L.FUNCS - L.NATIVE):
        fn, code = L.lift(a, cc, "mem")
        t = L.fastify(L.render(fn, code, "mem"))
        parts = re.split(r"(P\(0x[0-9a-f]+u\);)", t)
        for i in range(1, len(parts) - 1, 2):
            pc = int(parts[i][4:-3], 16)
            k = len(RX_WR.findall(parts[i + 1]))
            if k:
                out[pc] = (a, k)
            if "UNHANDLED(0x" in parts[i + 1] and k == 0:
                UNH.add(pc)
    return out


EAKIND = {}


def verdicts(F):
    """final pass over every reached function: pc -> True when some memory write of the instruction may touch graphics RAM."""
    verdict = {}
    for f in sorted(FN):
        if F.E[f] is None:
            continue
        _, _, _, _, final = analyze(F, f, False, True)
        for pc, lst in final.items():
            verdict[pc] = verdict.get(pc, False) or any(ea_hits(ea, n) for ea, n in lst)
            for ea, n in lst:
                if ea_hits(ea, n):
                    EAKIND.setdefault(pc, []).append((f, "T" if ea is None else ("[%x,%x]" % ea if type(ea) is tuple else str(ea))))
    return verdict


def run():
    sites = lifter_store_sites()
    U, callers = prepare()
    F = solve(U, callers)
    v = verdicts(F)
    return sites, v, F, U


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    sites, verdict, F, U = run()
    unsafe = {pc for pc in sites if verdict.get(pc, True)}
    for k, (seq, pc) in sorted(G.why.items(), key=lambda kv: kv[1])[:int(os.environ.get("PAL_WHY", "40"))]:
        r = decode(pc)
        print("taint", seq, k, "first at", hex(pc), r.m, r.raw)
    print("instructions the lifter cannot lift (end of path)", len(UNH))
    print("computed call targets", len(UIND))
    print("functions", len(FN), "unknown entries", len(U), "reached", sum(1 for f in F.E if F.E[f] is not None))
    print("lifter store sites", len(sites), "proved safe", len(sites) - len(unsafe), "marked", len(unsafe))
    miss = [pc for pc in sites if pc not in verdict]
    print("sites with no store seen by the analysis", len(miss), [hex(x) for x in miss[:10]])
    pal = {int(l.split("#")[0].strip(), 16) for l in open(os.environ.get("PALTAP", "")) if l.split("#")[0].strip()}
    print("tapped sites", len(pal), "marked", len(pal & unsafe), "in the generic set", len(pal & set(sites)), "tapped generic not marked", [hex(x) for x in sorted((pal & set(sites)) - unsafe)])
    print("tapped sites that are constant address stores (the I/O path marks them at run time)", len(pal - set(sites)))
    if os.environ.get("PAL_DUMP"):
        with open(os.environ["PAL_DUMP"], "w") as o:
            for pc in sorted(unsafe):
                k = EAKIND.get(pc, [(0, "missing")])
                o.write("%x" % pc + chr(9) + "%x" % k[0][0] + chr(9) + k[0][1] + chr(9) + " ".join(decode(pc).raw) + chr(10))
    if cmd == "write":
        pre = sys.argv[2]
        # all: every store that is not proved to miss graphics RAM (sound under S1 to S6); hit: only the stores whose address the analysis knows to lie in graphics RAM (a pointer interval that reaches it)
        for mode in ("all", "hit"):
            sel = unsafe if mode == "all" else {pc for pc in unsafe if any(k[1].startswith("[") for k in EAKIND.get(pc, []))}
            out = pathlib.Path(pre + "_" + mode + ".txt")
            with open(out, "w") as o:
                o.write("# paldirty: %d store sites of the static analysis (tools/code/palstat.py, mode %s) that may write the CPS palette page; game derived, not in git" % (len(sel), mode) + chr(10))
                for pc in sorted(sel):
                    o.write("%x" % pc + chr(10))
            print("wrote", out, len(sel))
