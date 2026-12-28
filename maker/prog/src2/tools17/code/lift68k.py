#!/usr/bin/env python
# Origin: adapted from the owner's AvP tool tools/lift68k.py (AvP release-beta worktree). Retargeted to MvC (4 MB program, work RAM 0xff0000, a5 = 0xff8000).
"""Throwaway 68000-to-C lifter, first-gate version. Output is ROM-derived: MVC_CODE_OUT/lift only (never in git).

usage: lift68k.py OUTDIR MODE [ADDR ...|@file]    MODE: mem = registers in a global struct; local = cached in locals
One C function per recovered function, flat big-endian memory through a page map, a5 known constant.
Flags are C locals with per-function liveness; stored to the struct only where a caller reads them.
Limits, reported in stats.json: unhandled mnemonics, stack-return manipulation, unresolved indirect jumps.
"""
import collections
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
sys.argv, _argv = sys.argv[:1] + ["style"], sys.argv
import importlib.util
spec = importlib.util.spec_from_file_location("cfg", pathlib.Path(__file__).parent / "cfg68k.py")
cfg = importlib.util.module_from_spec(spec)
_saved = sys.modules.get("__main__")
spec.loader.exec_module(cfg)
sys.argv = _argv

class _Insn:
    """capstone's result, with the shift and rotate family decoded from the opcode bits: capstone 5.0.7 reads the byte-size register and
    immediate ROXL/ROXR forms (and others in that family) as long-size ones, which the semantics audit caught (tools/host/audit)."""
    def __init__(self, i, mnemonic, op_str):
        self.mnemonic, self.op_str, self.size = mnemonic, op_str, i.size


_orig_insn = cfg.insn


def _insn(a):
    i = _orig_insn(a)
    if i is None or a & 1:
        return i
    w = (cfg.OP[a] << 8) | cfg.OP[a + 1]
    if (w & 0xf000) == 0xe000 and (w & 0xc0) != 0xc0:           # register or immediate shift, rotate (not the memory forms)
        typ = ["as", "ls", "rox", "ro"][(w >> 3) & 3]
        sz = "bwl"[(w >> 6) & 3]
        cnt = (w >> 9) & 7
        src = f"d{cnt}" if (w >> 5) & 1 else f"#${cnt or 8:x}"
        return _Insn(i, f"{typ}{'l' if (w >> 8) & 1 else 'r'}.{sz}", f"{src}, d{w & 7}")
    return i


cfg.insn = _insn
D = json.load(open(cfg.OUT / f"cfg_{__import__('os').environ.get('LIFT_CFG', 'dyn')}.json"))
SEEN = {int(k, 16): v for k, v in D["seen"].items()}
FUNCS = set(D["funcs"])
TABLES = {int(k, 16): v for k, v in D["tables"].items()}
import os as _os
BASE_FUNCS = set(FUNCS)
_SPLIT = cfg.OUT / f"split_{_os.environ.get('LIFT_CFG', 'dyn')}{'_n' if _os.environ.get('LIFT_NATIVE') == '1' else ''}.json"
if _os.environ.get("LIFT_SPLIT", "1") != "0" and _SPLIT.exists():
    FUNCS |= set(json.load(open(_SPLIT)))
# The cooperative task kernel and its trap bodies are replaced by the host runner / Saturn runtime, not lifted (LIFT_NATIVE=1):
# 0x318 scheduler loop (with the 0x370..0x3a0 switch code), 0x3ae..0x500 trap #0 to #7 and #12 bodies. The wrappers around them are lifted.
_FLAGIN = cfg.OUT / f"flagin_{_os.environ.get('LIFT_CFG', 'dyn')}{'_n' if _os.environ.get('LIFT_NATIVE') == '1' else ''}.json"
EXTLIVE = {int(k, 16): set(v) for k, v in json.load(open(_FLAGIN)).items()} if _os.environ.get("LIFT_SPLIT", "1") != "0" and _FLAGIN.exists() else {}
FLAGIN = {k for k, v in EXTLIVE.items() if v}
NATIVE = {0x318, 0x3ae, 0x3e6, 0x40c, 0x454, 0x498, 0x4be, 0x4da, 0x4ec, 0x500} if _os.environ.get("LIFT_NATIVE") == "1" else set()
CCRET_SET = {"z", "n", "c", "v"} | ({"x"} if _os.environ.get("LIFT_AUDIT") == "1" else set())   # audit: X is also live at a flag-returning rts
RETPUSH = _os.environ.get("LIFT_RET", "0") == "1"      # push the 68000 return address around each call so stack arguments and stack contents match
import liftopt
# lane liftopt (106): pass (a), the 68000 registers of a hot function in C locals (tools/code/liftopt.py). LIFT_REGLOC=1, LIFT_REGLOC_LIST=file of hex entries (unset: all), LIFT_SUMS=call summaries (`lift68k.py sums OUT.json`)
REGLOC = _os.environ.get("LIFT_REGLOC", "0") == "1"
REGLOC_LIST = {int(l.split("#")[0].strip(), 16) for l in open(_os.environ["LIFT_REGLOC_LIST"]) if l.split("#")[0].strip()} if _os.environ.get("LIFT_REGLOC_LIST") else None
SUMS = liftopt.Sums(_os.environ["LIFT_SUMS"]) if REGLOC and _os.environ.get("LIFT_SUMS") else None
REGLOC_N = int(_os.environ.get("LIFT_REGLOC_N", "0"))      # selective form: only the N most named registers of a function live in locals (0 = all but a7)
REGLOC_STAT = collections.Counter()
stats = collections.Counter()
ABORTS = set()
unh = collections.Counter()
COND = {"eq": "fz", "ne": "!fz", "cc": "!fc", "hs": "!fc", "cs": "fc", "lo": "fc", "pl": "!fn", "mi": "fn",
        "vc": "!fv", "vs": "fv", "hi": "(!fc&&!fz)", "ls": "(fc||fz)", "ge": "(fn==fv)", "lt": "(fn!=fv)",
        "gt": "(!fz&&fn==fv)", "le": "(fz||fn!=fv)", "t": "1", "f": "0", "ra": "0"}
FLAGS_OF = {"eq": "z", "ne": "z", "cc": "c", "hs": "c", "cs": "c", "lo": "c", "pl": "n", "mi": "n", "vc": "v", "vs": "v",
            "hi": "cz", "ls": "cz", "ge": "nv", "lt": "nv", "gt": "znv", "le": "znv"}
CT = {1: "u8", 2: "u16", 4: "u32"}
ST = {1: "s8", 2: "s16", 4: "s32"}
MASK = {1: "0xffu", 2: "0xffffu", 4: "0xffffffffu"}


def split_ops(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([":
            depth += 1
        if ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def num(s):
    s = s.strip()
    neg = s.startswith("-")
    s = s.lstrip("-").lstrip("$")
    v = int(s, 16)
    return -v if neg else v


class Fn:
    def __init__(self, entry):
        self.entry = entry
        self.body = {}
        self.labels = set()
        self.lines = []
        self.tmp = 0
        self.regs = set()

    def reg(self, r):
        self.regs.add(r)
        return r


def reg_read(fn, r, size):
    fn.reg(r)
    return f"(({CT[size]}){r})"


def reg_write(fn, r, size, v):
    fn.reg(r)
    if size == 4 or r[0] == "a":
        return f"{r}=(u32)({v});" if size == 4 else f"{r}=(u32)(s32)(s16)({v});"
    m = {1: "0xffffff00u", 2: "0xffff0000u"}[size]
    return f"{r}=({r}&{m})|(({CT[size]})({v}));"


def is_io(c):
    return c is not None and 0x400000 <= c < 0xff0000      # CPS2: object RAM, QSound RAM, I/O ports, CPS-A/B registers, VRAM


def mem_read(addr, size, const=None):
    if is_io(const):
        return f"(({CT[size]})IOR{size * 8}(0x{const:x}u))"
    if const is not None and const >= 0xff0000:
        return f"RAM{size * 8}(0x{const - 0xff0000:x})"
    if const is not None and const < 0x400000:
        return f"ROM{size * 8}(0x{const:x})"
    return f"RD{size * 8}({addr})"


def mem_write(addr, size, v, const=None):
    if is_io(const):
        return f"IOW{size * 8}(0x{const:x}u,({CT[size]})({v}));"
    if const is not None and const >= 0xff0000:
        return f"RAMW{size * 8}(0x{const - 0xff0000:x},({CT[size]})({v}));"
    return f"WR{size * 8}({addr},({CT[size]})({v}));"


class Operand:
    """Parsed 68000 operand: pre and post statements, plus read and write forms."""

    def __init__(self, fn, text, size):
        self.fn, self.t, self.size = fn, text, size
        self.pre, self.post = [], []
        t = text
        self.kind = None
        self.const = None
        self.pcrel = False             # pc-relative reads go through the board's opcode space
        step = 2 if size == 1 and t.startswith(("-(a7", "(a7")) else size
        if t.startswith("#"):
            self.kind, self.val = "imm", num(t[1:]) & 0xffffffff
        elif re.fullmatch(r"[da][0-7]", t):
            self.kind, self.r = "reg", t
        elif (m := re.fullmatch(r"\(a([0-7])\)\+", t)):
            r = fn.reg(f"a{m[1]}")
            self.kind, self.addr = "mem", f"t{fn.tmp}"
            self.pre.append(f"u32 t{fn.tmp}={r};{r}+={step};")
            fn.tmp += 1
        elif (m := re.fullmatch(r"-\(a([0-7])\)", t)):
            r = fn.reg(f"a{m[1]}")
            self.kind, self.addr = "mem", r
            self.pre.append(f"{r}-={step};")
        elif (m := re.fullmatch(r"\(a([0-7])\)", t)):
            self.kind, self.addr = "mem", fn.reg(f"a{m[1]}")
        elif (m := re.fullmatch(r"(-?\$[0-9a-f]+)\(a([0-7])\)", t)):
            d = num(m[1])
            if m[2] == "5":
                self.kind, self.const = "mem", (0xff8000 + d) & 0xffffff
                self.addr = f"0x{self.const:x}u"
            else:
                self.kind, self.addr = "mem", f"({fn.reg('a' + m[2])}+({d}))"
        elif (m := re.fullmatch(r"(?:(-?\$[0-9a-f]+))?\(a([0-7]),\s*([da][0-7])\.([wl])\)", t)):
            d = num(m[1]) if m[1] else 0
            ix = fn.reg(m[3])
            ix = f"(s32)(s16){ix}" if m[4] == "w" else ix
            self.kind, self.addr = "mem", f"({fn.reg('a' + m[2])}+({d})+{ix})"
        elif (m := re.fullmatch(r"\$([0-9a-f]+)\(pc\)", t)):
            self.kind, self.const = "mem", int(m[1], 16)
            self.addr = f"0x{self.const:x}u"
            self.pcrel = True
        elif (m := re.fullmatch(r"\$([0-9a-f]+)\(pc,\s*([da][0-7])\.([wl])\)", t)):
            ix = fn.reg(m[2])
            ix = f"(s32)(s16){ix}" if m[3] == "w" else ix
            self.kind, self.addr = "mem", f"(0x{int(m[1], 16):x}u+{ix})"
            self.pcrel = True
        elif (m := re.fullmatch(r"\$([0-9a-f]+)\.([wl])", t)):
            v = int(m[1], 16)
            if m[2] == "w" and v >= 0x8000:
                v |= 0xff0000
            self.kind, self.const = "mem", v & 0xffffff
            self.addr = f"0x{v:x}u"      # lea and pea need the full 32-bit absolute; the access path uses the 24-bit const
        else:
            raise ValueError("operand " + t)

    def read(self):
        if self.kind == "imm":
            return f"(({CT[self.size]})0x{self.val:x}u)"
        if self.kind == "reg":
            return reg_read(self.fn, self.r, self.size)
        if self.pcrel:
            return f"OP{self.size * 8}({self.addr})"
        return mem_read(self.addr, self.size, self.const)

    def write(self, v):
        if self.kind == "reg":
            return reg_write(self.fn, self.r, self.size, v)
        return mem_write(self.addr, self.size, v, self.const)


def nz(size, v):
    return f"fz=(({CT[size]})({v}))==0;fn=(({ST[size]})({v}))<0;"


def fl(live, want, text):
    return text if want & live else ""


def base_cc(m):
    return m[1:] if m.startswith("b") else m[2:] if m.startswith("db") else m[1:]


def uses_defs(i):
    """Flag use and def sets of one instruction, for liveness."""
    m = i.mnemonic.split(".")[0]
    use, defs = set(), set()
    if m in ("move", "andi", "ori", "eori") and ("sr" in i.op_str or "ccr" in i.op_str):
        return set("zncvx"), set("zncvx")
    if (m[0] == "b" and m[1:] in FLAGS_OF) or (m[0] == "s" and m[1:] in FLAGS_OF):
        use = set(FLAGS_OF[m[1:]])
    elif m.startswith("db") and m[2:] in FLAGS_OF:
        use = set(FLAGS_OF[m[2:]])
    elif m in ("addx", "subx", "negx", "roxl", "roxr", "abcd", "sbcd", "nbcd"):
        use = {"x", "z"}
    if m in ("move", "moveq", "and", "andi", "or", "ori", "eor", "eori", "not", "clr", "tst", "ext", "swap", "mulu", "muls",
             "divu", "divs", "rol", "ror"):
        defs = {"z", "n", "c", "v"}
    elif m in ("add", "addi", "addq", "sub", "subi", "subq", "neg", "addx", "subx", "negx", "abcd", "sbcd", "nbcd", "lsl", "lsr", "asl", "asr", "roxl", "roxr"):
        defs = set("zncvx")
        if m in ("lsl", "lsr", "asl", "asr", "roxl", "roxr") and re.match(r"d[0-7],", i.op_str):
            defs = set("zncv")          # count in a register: a count of 0 leaves X unchanged
        if m in ("abcd", "sbcd", "nbcd", "addx", "subx", "negx"):
            defs = set("ncvx")          # Z is only ever cleared by these, never set: it is also an input
    elif m in ("cmp", "cmpi", "cmpa", "cmpm"):
        defs = {"z", "n", "c", "v"}
    elif m in ("btst", "bset", "bclr", "bchg"):
        defs = {"z"}
    if m in ("addq", "subq") and re.search(r",\s*a[0-7]$", i.op_str):
        defs = set()
    return use, defs


def collect(entry):
    """Instructions of the function: follow branches and tables, stop at other function entries."""
    body, labels = {}, set()
    work = [entry]
    while work:
        a = work.pop()
        while a not in body and a in SEEN:
            if a != entry and (a in FUNCS or a in NATIVE):
                break
            i = cfg.insn(a)
            body[a] = i
            m = i.mnemonic.split(".")[0]
            nxt = a + i.size
            if m == "bra" or (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
                t = cfg.hexval(i.op_str.split(",")[-1])
                labels.add(t)
                work.append(t)
                if m == "bra":
                    break
            elif m == "jmp":
                pc = re.search(r"\$([0-9a-f]+)\(pc,", i.op_str)
                if pc and int(pc[1], 16) in TABLES:
                    for t in TABLES[int(pc[1], 16)]:
                        labels.add(t)
                        work.append(t)
                break
            elif m in ("rts", "rte", "rtr", "stop"):
                break
            a = nxt
    return body, labels


def succ_of(a, i):
    """Control-flow successors of one instruction as collect() follows them (same rules)."""
    m = i.mnemonic.split(".")[0]
    nxt = a + i.size
    if m == "bra":
        return [cfg.hexval(i.op_str.split(",")[-1])]
    if (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
        return [cfg.hexval(i.op_str.split(",")[-1]), nxt]
    if m == "jmp":
        pc = re.search(r"\$([0-9a-f]+)\(pc,", i.op_str)
        return list(TABLES.get(int(pc[1], 16), [])) if pc and int(pc[1], 16) in TABLES else []
    if m in ("rts", "rte", "rtr", "stop"):
        return []
    return [nxt]


def split_shared(funcs):
    """Tail-duplication removal. Where two or more function bodies reach the same code, the shared code becomes its own function and
    each user ends in a tail call (CCOUT();f_x();return;) instead of holding a copy. A shared region starts at an address whose
    owner set is larger than that of one of its predecessors. Iterates to a fixed point; returns the set of new entries."""
    global FUNCS
    FUNCS = set(funcs)
    added = set()
    for _ in range(32):
        bodies = {f: collect(f)[0] for f in sorted(FUNCS)}
        own = collections.defaultdict(set)
        for f, b in bodies.items():
            for a in b:
                own[a].add(f)
        new = set()
        for f, b in bodies.items():
            for a, i in b.items():
                for s in succ_of(a, i):
                    if s in b and s not in FUNCS and own[s] != own[a]:
                        new.add(s)
        if not new:
            break
        FUNCS |= new
        added |= new
    return added


_IND = {}


def indirect_targets(a, i):
    """Code targets of a computed jmp/jsr (aN) recovered by the boundary pass (pointer tables, word-offset tables); [] when unresolved."""
    if a not in _IND:
        try:
            r = cfg.table_from_prev(cfg.static_prev(a, 6), i.op_str)
        except Exception:
            r = None
        _IND[a] = list(r[1]) if r else []
    return _IND[a]


def liveness(entry, ccret):
    """Flag liveness of one function: returns body, labels, order, successors and the live-in flag sets per instruction."""
    body, labels = collect(entry)
    order = sorted(body)
    # successors for flag liveness
    succ = {}
    for a in order:
        i = body[a]
        m = i.mnemonic.split(".")[0]
        s = []
        nxt = a + i.size
        if m == "bra":
            s = [cfg.hexval(i.op_str)]
        elif (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
            s = [cfg.hexval(i.op_str.split(",")[-1]), nxt]
        elif m == "jmp":
            pc = re.search(r"\$([0-9a-f]+)\(pc,", i.op_str)
            if pc:
                s = list(TABLES.get(int(pc[1], 16), []))
            elif re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", i.op_str.strip()):
                s = [cfg.hexval(i.op_str)]
            else:      # computed tail jump: the target reads whatever flags it reads at entry; unresolved targets read all (-1 is a sentinel)
                s = indirect_targets(a, i) or [-1]
        elif m in ("rts", "rte", "rtr", "stop"):
            s = []
        else:
            s = [nxt]
        succ[a] = s
    live = {a: set() for a in order}
    changed = True
    while changed:
        changed = False
        for a in reversed(order):
            i = body[a]
            m = i.mnemonic.split(".")[0]
            u, d = uses_defs(i)
            if m in ("jsr", "bsr") and re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", i.op_str.strip()):
                u = u | EXTLIVE.get(cfg.hexval(i.op_str), set())      # a callee that reads flags at entry reads the caller's
            out = set()
            for s in succ[a]:
                if s in live:
                    out |= live[s]
                else:
                    out |= EXTLIVE.get(s, set("zncvx"))     # a tail call or a split function reads what its target reads at entry (unknown target: all)
            if m == "rts" and entry in ccret:
                out |= CCRET_SET
            new = u | (out - d)
            if m in ("jsr", "bsr"):
                new = out - {"z", "n", "c", "v", "x"} if False else new
            if new != live[a]:
                live[a] = new
                changed = True
    return body, labels, order, succ, live


def compute_flagin(funcs):
    """Flag sets live at each function's entry (a caller's compare feeding the callee's branch), by fixed point over tail calls and splits:
    callers store the flags before calling a function whose set is not empty. Returns {entry: letters}."""
    global EXTLIVE
    EXTLIVE = {f: set() for f in funcs}
    fl = [f for f in sorted(funcs) if f not in NATIVE]
    for _ in range(40):
        changed = False
        for f in fl:
            try:
                new = liveness(f, set())[4].get(f, set())
            except Exception:
                continue
            if new != EXTLIVE[f]:
                EXTLIVE[f] = new
                changed = True
        if not changed:
            break
    return {f"{k:x}": "".join(sorted(v)) for k, v in EXTLIVE.items() if v}


SPRITE_ON = _os.environ.get("LIFT_SPRITE", "1") == "1"      # the sprite loop island (runtime lane 4) when islands are on
ISLANDS = _os.environ.get("LIFT_ISLANDS", "0") == "1"      # native islands (runtime lane 3): hot loops replaced by saturn/game C when the lifted function reaches them
ISLAND_STATS = collections.Counter()
PACE_LEVEL = int(_os.environ.get("LIFT_PACE", "0") or 0)      # 1: a charge per basic block, 2: also a charge point before every instruction that touches memory (exact for what an interrupt can change)
PACE_FORM = int(_os.environ.get("LIFT_PACE_FORM", "1") or 1)      # 1: every basic block charges its exact 68000 cycles; 2 (lane pacing2): one charge per function and per loop, the mean cost of the region from a host profile (LIFT_PACE_PROF)
PACE_BCC_AVG = _os.environ.get("LIFT_PACE_BCC", "") == "avg"      # lane pacing2: a conditional branch is charged its mean (taken and not taken) and the taken path carries no PACEX
PACE_ONLY = None      # lane pacing2: LIFT_PACE_ONLY=file (hex function addresses): only these functions charge (the ones the host runs in busy frames, host_kernel.c PACEHEAVY)
if _os.environ.get("LIFT_PACE_ONLY"):
    PACE_ONLY = {int(x, 16) for x in open(_os.environ["LIFT_PACE_ONLY"]).read().split()}
PACE_ON = PACE_LEVEL > 0      # pacing lane (RUNTIME.md section 36): every basic block charges the 68000 clock cycles it costs (PACE), branches their taken extra, shifts and multiplies their data dependent part
PACE_BASE = PACE_ON
if PACE_ON:
    import cyc68k as _cyc


_PROF = None


def pace_prof():
    """profile of the exact charge form from the host runner (tools/code/pacemerge.py): u32 execution count and s64 charged cycles per even address"""
    global _PROF
    if _PROF is None:
        import struct as _st
        raw = open(_os.environ["LIFT_PACE_PROF"], "rb").read()
        n = 0x80000
        assert raw[:4] == b"PPR1" and len(raw) == 4 + n * 12
        _PROF = (memoryview(raw)[4:4 + n * 4].cast("I"), memoryview(raw)[4 + n * 4:].cast("q"))
    return _PROF


def pace_regions(order, body, entry):
    """Form 2: charge regions of a function. The function (its code outside any loop) is charged once at the entry, each loop (innermost, its address span [head, back branch]) once at its head,
    the mean charged cycles of the region per execution of its anchor in the profile. Returns {anchor: (cycles, is_loop_head)}."""
    cnt, cost = pace_prof()
    spans = {}
    for a in order:
        m = body[a].mnemonic.split(".")[0]
        if m == "bra" or (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
            try:
                t = cfg.hexval(body[a].op_str.split(",")[-1].strip())
            except (ValueError, TypeError):
                continue
            if t in body and t <= a:
                spans[t] = max(spans.get(t, 0), a + body[a].size)
    anchors = [entry] + sorted(spans)
    reg = {}
    for a in order:
        best = entry
        bs = 1 << 30
        for h, e in spans.items():
            if h <= a < e and e - h < bs:
                best, bs = h, e - h
        reg.setdefault(best, []).append(a)
    out = {}
    for anc in anchors:
        xs = reg.get(anc, [])
        n = cnt[anc >> 1]
        tot = sum(cost[x >> 1] for x in xs)
        if n > 0:
            c = (tot + n // 2) // n
        else:       # never executed in the profile: the static sum of the region (every instruction once)
            c = sum(pace_cost(x)[0] for x in xs)
        out[anc] = (max(int(c), 0), anc != entry)
    return out


def pace_cost(a):
    """(base cycles, kind, arg) of the instruction at a, from the opcode word and the two words after it"""
    w = cfg.be16(a)
    ex = (cfg.be16(a + 2) if a + 2 < len(cfg.OP) - 1 else 0, cfg.be16(a + 4) if a + 4 < len(cfg.OP) - 1 else 0)
    try:
        return _cyc.cost(w, ex)
    except (ValueError, KeyError):
        return 0, "", 0


PACE_CHECK = set()
_PACE_TERM = {"bra", "jmp", "rts", "rte", "rtr", "jsr", "bsr", "trap", "stop"}
_PACE_STACK = {"jsr", "bsr", "rts", "rte", "rtr", "pea", "link", "unlk", "trap"}
_REGOP = re.compile(r"^(d[0-7]|a[0-7]|sp|usp|sr|ccr|#.*)$")


def _pace_mem(i, m):
    """the instruction reads or writes memory (an interrupt landing before it or after it can make a difference): a memory operand, or the stack"""
    if m in _PACE_STACK:
        return True
    if m in ("lea", "bra", "jmp", "nop") or (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
        return False
    for o in split_ops(i.op_str):
        o = o.strip()
        if _REGOP.match(o) or re.fullmatch(r"[da][0-7](-[da][0-7])?(/[da][0-7](-[da][0-7])?)*", o):
            continue
        return True
    return False


def _pace_term(m):
    return m in _PACE_TERM or (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db")


def pace_groups(order, body, labels, entry):
    """Charge points: a group starts at a branch target, the entry, the instruction after a branch or call, or after a gap in the address order; its charge is the base cycles of every instruction up to and
    including the next branch or call. A conditional branch is charged as not taken (PACEX adds the taken difference on the taken path)."""
    groups, cur, prev_end = {}, None, None
    back = {entry}      # the charge points that also check the clock: the function entry and every loop head (the target of a backward branch)
    for a in order:
        m = body[a].mnemonic.split(".")[0]
        if m == "bra" or (m[0] == "b" and m[1:] in FLAGS_OF) or m.startswith("db"):
            try:
                t = cfg.hexval(body[a].op_str.split(",")[-1].strip())
            except (ValueError, TypeError):
                continue
            if t in body and t <= a:
                back.add(t)
    PACE_CHECK.clear()
    for a in order:
        m = body[a].mnemonic.split(".")[0]
        if cur is None or a in labels or a == entry or prev_end != a or (PACE_LEVEL >= 2 and _pace_mem(body[a], m)):
            cur = a
            groups[cur] = 0
            if PACE_LEVEL >= 3 and a in back:
                PACE_CHECK.add(a)
        groups[cur] += pace_cost(a)[0]
        if PACE_BCC_AVG:
            _k, _g = pace_cost(a)[1:]
            if _k == "bcc" and _g:
                groups[cur] += _g // 2
        prev_end = a + body[a].size
        if _pace_term(m):
            cur = None
    return groups


def pc_sum(body, x0, x1):
    """68000 base cycles of the instructions from x0 up to (not including) x1"""
    t = 0
    while x0 < x1:
        t += pace_cost(x0)[0]
        x0 += body[x0].size if x0 in body else cfg.insn(x0).size
    return t


def pc_dbra(a):
    """(base, extra when the counter expires) of the dbra at a"""
    return pace_cost(a)[0], pace_cost(a)[2][1]


def island_objcopy(body, live, a):
    """The object list copy loop: at `a` movea.l #imm,a0 ; movem.l (a0)+,d1-d2 ; tst.l d1 ; beq.w end ; move.l d1,(a4)+ ; move.l d2,(a4)+ ; dbra d0,loop.
    Returns (source address, address after the loop) or None. The loop must be entered only at its head by the dbra, the beq must skip to the dbra,
    and the flags must be dead after the loop (the island leaves them alone)."""
    seq = []
    x = a
    for _ in range(7):
        i = body.get(x)
        if i is None:
            return None
        seq.append((x, i.mnemonic, i.op_str.replace(" ", "")))
        x += i.size
    ops = [t[1:] for t in seq]
    m = re.fullmatch(r"#\$([0-9a-f]+),a0", ops[0][1])
    if ops[0][0] != "movea.l" or not m:
        return None
    head, dbra = seq[1][0], seq[6][0]
    if ops[1] != ("movem.l", "(a0)+,d1-d2") or ops[2] != ("tst.l", "d1") or ops[3][0] not in ("beq.w", "beq.b"):
        return None
    if cfg.hexval(seq[3][2]) != dbra or ops[4] != ("move.l", "d1,(a4)+") or ops[5] != ("move.l", "d2,(a4)+"):
        return None
    if ops[6][0] != "dbra" or ops[6][1] != "d0,$%x" % head:
        return None
    end = dbra + body[dbra].size
    if end not in body or (live.get(end, set("zncvx")) & set("zncv")):
        return None
    return int(m[1], 16), end


SPRITE_SEQ = [("move.l", "(a1)+,d2"), ("move.b", "(a2)+,d0"), ("ext.w", "d0"), ("swap", "d4"), ("add.w", "d0,d4"), ("swap", "d4"), ("move.b", "(a2)+,d0"), ("ext.w", "d0"),
              ("add.w", "d0,d4"), ("and.l", "d6,d4"), ("or.l", "d1,d4"), ("move.l", "d4,(a4)+"), ("move.l", "d2,(a4)+")]


def island_sprite(body, labels, a):
    """The sprite entry loop of 0x24c2a (head 0x24e54): move.l (a1)+,d2 ; two move.b (a2)+,d0 / ext.w / add.w steps on the halves of d4 ; and.l d6,d4 ; or.l d1,d4 ; two stores through a4 ; dbra d7,head.
    Returns the address after the dbra, or None. Nothing but the head may be a branch target inside the loop (the island leaves with every flag the last or.l sets)."""
    x = a
    for mn, op in SPRITE_SEQ:
        i = body.get(x)
        if i is None or i.mnemonic != mn or i.op_str.replace(" ", "") != op:
            return None
        x += i.size
    i = body.get(x)
    if i is None or i.mnemonic != "dbra" or i.op_str.replace(" ", "") != "d7,$%x" % a:
        return None
    end = x + i.size
    if end not in body or any(y in labels for y in range(a + 1, end)):
        return None
    return end


def island_fill2(body, live, a):
    """The graphics RAM fill loop: at `a` move.w dX,(aN)+ ; move.w dY,(aN)+ ; cmpa.l aM,aN ; blt a. Returns (aN, dX, dY, aM, address after the loop) or None.
    The flags the loop leaves are those of the last compare; the island computes them."""
    seq = []
    x = a
    split = False       # lane speed: the blt may sit in the next function (a shared tail entry: 0x1374 / 0x137e); the island then leaves through the tail call after the cmpa
    for k in range(4):
        i = body.get(x)
        if i is None and k == 3 and x not in body:
            i, split = cfg.insn(x), True
        if i is None:
            return None
        seq.append((i.mnemonic, i.op_str.replace(" ", "")))
        x += i.size
    if split:
        x -= i.size       # the address of the blt: the tail call that follows the cmpa
    m0 = re.fullmatch(r"(?:d([0-7])|#\$([0-9a-f]+)),\(a([0-7])\)\+", seq[0][1])      # lane speed: the word may also be an immediate (0x137e: move.w #$20,(a0)+)
    m1 = re.fullmatch(r"(?:d([0-7])|#\$([0-9a-f]+)),\(a([0-7])\)\+", seq[1][1])
    m2 = re.fullmatch(r"a([0-7]),a([0-7])", seq[2][1])
    if seq[0][0] != "move.w" or seq[1][0] != "move.w" or seq[2][0] != "cmpa.l" or seq[3][0] not in ("blt.b", "blt.w") or not (m0 and m1 and m2):
        return None
    if m0[3] != m1[3] or m2[2] != m0[3] or m2[1] == m0[3] or cfg.hexval(seq[3][1]) != a or (x not in body and not split):
        return None
    v0 = "d" + m0[1] if m0[1] else "0x%xu" % int(m0[2], 16)
    v1 = "d" + m1[1] if m1[1] else "0x%xu" % int(m1[2], 16)
    return "a" + m0[3], v0, v1, "a" + m2[1], x


GL_KINDS = [k for k in _os.environ.get("LIFT_GL_KINDS", "lfill_cmp,rmw,movor,tile").split(",") if k]   # lfill_dbra is off by default: clean on the host, fatal in the Saturn image (RUNTIME.md section 31); LIFT_GL_KINDS=lfill_dbra,... turns it on      # bisect aid: only the kernels whose name contains one of these (lfill_dbra, lfill_cmp, rmw, tile, movor)
GL_ON = _os.environ.get("LIFT_GL", "1") == "1"       # the graphics RAM set-up loop islands (lane speed, saturn/game/mvc_gfxloops.h) when islands are on


def _gl_op(body, x):
    i = body.get(x)
    return None if i is None else (i.mnemonic, i.op_str.replace(" ", ""), i.size)


def _gl_tile_inner(body, a):
    """The tile loop at its head `a` (moveq #0,d0 ; ... ; dbra d5,a). Returns (offsets, increment, long index flag, address after the dbra) or None."""
    seq = []
    x = a
    for _ in range(4 + 12 + 2):
        t = _gl_op(body, x)
        if t is None:
            return None
        seq.append(t)
        x += t[2]
    head = [t[:2] for t in seq[:4]]
    if head[:3] != [("moveq", "#$0,d0"), ("move.w", "(a1)+,d0"), ("lsl.l", "#$4,d0")] or head[3] not in (("lea.l", "(a0,d0.w),a3"), ("lea.l", "(a0,d0.l),a3")):
        return None
    lng = 1 if head[3][1] == "(a0,d0.l),a3" else 0
    offs = []
    for j in range(4):
        t0, t1, t2 = seq[4 + 3 * j:7 + 3 * j]
        if t0[:2] != ("move.l", "(a3)+,d2") or t1[:2] != ("add.l", "d1,d2"):
            return None
        mo = re.fullmatch(r"d2,(?:\$([0-9a-f]+))?\(a4\)", t2[1]) if t2[0] == "move.l" else None
        if not mo:
            return None
        offs.append(int(mo[1], 16) if mo[1] else 0)
    ml = re.fullmatch(r"\$([0-9a-f]+)\(a4\),a4", seq[16][1]) if seq[16][0] == "lea.l" else None
    md = re.fullmatch(r"d5,\$([0-9a-f]+)", seq[17][1]) if seq[17][0] == "dbra" else None
    if not ml or not md or int(md[1], 16) != a:
        return None
    return offs, int(ml[1], 16), lng, x


def island_gl(body, labels, live, a):
    """Graphics RAM set-up loops of the board (lane speed). Returns (kernel call text, address after the loop, registers used, live flag mask) or None. The call text uses d_ = R->d, a_ = R->a, fl_.
    Shapes (each loop head `a` is its own dbra / bhi target and nothing else inside is a branch target):
      lfd:  k x move.l dV,(aA)+ ; dbra dC,a          lfc: move.l dV,(aA)+ ; cmpa.l aA,aL ; bhi a
      and:  k x and.l dX,(aA)+ ; dbra dC,a            andor: k x (and.l dX,(aA) ; or.l dY,(aA)+) ; dbra dC,a
      tile: moveq #0,d0 ; move.w (a1)+,d0 ; lsl.l #4,d0 ; lea (a0,d0.w),a3 ; 4 x (move.l (a3)+,d2 ; add.l d1,d2 ; move.l d2,off(a4)) ; lea inc(a4),a4 ; dbra d5,a
      movor: movem.l (a0)+,d0-d3 ; move.l #imm,d4 ; or.l d4,d0..d3 ; movem.l d0-d3,(a1) ; lea $10(a1),a1 ; dbra d7,a"""
    i0 = _gl_op(body, a)
    if i0 is None:
        return None
    mn, op, _ = i0

    def fin(call, end, regs):
        if end not in body or any(y in labels for y in range(a + 1, end)):
            return None
        return call, end, regs, "".join(f for f in "zncvx" if f in live.get(end, set("zncvx")))

    def dbra_to(x, r=None):
        t = _gl_op(body, x)
        if t is None or t[0] != "dbra":
            return None
        m = re.fullmatch(r"d([0-7]),\$([0-9a-f]+)", t[1])
        return (int(m[1]), x + t[2]) if m and int(m[2], 16) == a else None
    if mn == "move.l":
        m = re.fullmatch(r"d([0-7]),\(a([0-7])\)\+", op)
        if not m:
            return None
        k, x = 0, a
        while _gl_op(body, x) and _gl_op(body, x)[:2] == (mn, op) and k < 33:
            x += _gl_op(body, x)[2]
            k += 1
        r = dbra_to(x)
        if r and 1 <= k <= 32:
            return fin(f"mvc_gl_lfill_dbra(PAGE,R->d,R->a,fl_,{m[1]},{m[2]},{r[0]},{k}u)", r[1], ["d" + m[1], "a" + m[2], "d%d" % r[0]])
        t = _gl_op(body, x)
        if k == 1 and t and t[0] == "cmpa.l":
            mc = re.fullmatch(r"a([0-7]),a([0-7])", t[1])
            b = _gl_op(body, x + t[2])
            if mc and mc[1] == m[2] and b and b[0] in ("bhi.b", "bhi.w") and cfg.hexval(b[1]) == a:
                return fin(f"mvc_gl_lfill_cmp(PAGE,R->d,R->a,fl_,{m[1]},{m[2]},{mc[2]})", x + t[2] + b[2], ["d" + m[1], "a" + m[2], "a" + mc[2]])
        return None
    if mn == "and.l":
        m = re.fullmatch(r"d([0-7]),\(a([0-7])\)(\+?)", op)
        if not m:
            return None
        if m[3]:    # and only
            k, x = 0, a
            while _gl_op(body, x) and _gl_op(body, x)[:2] == (mn, op) and k < 33:
                x += _gl_op(body, x)[2]
                k += 1
            r = dbra_to(x)
            if r and 1 <= k <= 32:
                return fin(f"mvc_gl_rmw(PAGE,R->d,R->a,fl_,0u,{m[1]},{m[1]},{m[2]},{r[0]},{k}u)", r[1], ["d" + m[1], "a" + m[2], "d%d" % r[0]])
            return None
        k, x = 0, a
        while True:
            t1, t2 = _gl_op(body, x), _gl_op(body, x + (_gl_op(body, x) or (0, 0, 0))[2])
            if not (t1 and t2 and (t1[:2] == (mn, op)) and t2[0] == "or.l"):
                break
            mo = re.fullmatch(r"d([0-7]),\(a" + m[2] + r"\)\+", t2[1])
            if not mo or (k and mo[1] != yr):
                break
            yr = mo[1]
            x += t1[2] + t2[2]
            k += 1
            if k > 32:
                return None
        r = dbra_to(x)
        if r and k >= 1:
            return fin(f"mvc_gl_rmw(PAGE,R->d,R->a,fl_,1u,{m[1]},{yr},{m[2]},{r[0]},{k}u)", r[1], ["d" + m[1], "d" + yr, "a" + m[2], "d%d" % r[0]])
        return None
    if mn == "moveq" and op == "#$0,d0":
        r = _gl_tile_inner(body, a)
        if not r:
            return None
        offs, inc, lng, end = r
        return fin(f"mvc_gl_tile(PAGE,R->d,R->a,fl_,{offs[0]}u,{offs[1]}u,{offs[2]}u,{offs[3]}u,{inc}u,{lng}u,0u,0u,0u)", end, ["d0", "d1", "d2", "d5", "a0", "a1", "a3", "a4"])
    if mn == "lea.l" and op == "(a2),a4":      # the outer loop around the tile loop: lea (a2),a4 ; moveq #K,d5 ; inner ; lea step(a2),a2 ; dbra d6,a
        t1 = _gl_op(body, a + i0[2])
        mk = re.fullmatch(r"#\$([0-9a-f]+),d5", t1[1]) if t1 and t1[0] == "moveq" else None
        if not mk:
            return None
        h = a + i0[2] + t1[2]
        r = _gl_tile_inner(body, h)
        if not r:
            return None
        offs, inc, lng, e = r
        t2, t3 = _gl_op(body, e), None
        ms = re.fullmatch(r"\$([0-9a-f]+)\(a2\),a2", t2[1]) if t2 and t2[0] == "lea.l" else None
        t3 = _gl_op(body, e + t2[2]) if t2 else None
        md = re.fullmatch(r"d6,\$([0-9a-f]+)", t3[1]) if t3 and t3[0] == "dbra" else None
        if not ms or not md or int(md[1], 16) != a:
            return None
        end = e + t2[2] + t3[2]
        if end not in body or any(y in labels for y in range(a + 1, end) if y != h):
            return None
        return (f"mvc_gl_tile(PAGE,R->d,R->a,fl_,{offs[0]}u,{offs[1]}u,{offs[2]}u,{offs[3]}u,{inc}u,{lng}u,1u,{int(mk[1], 16)}u,{int(ms[1], 16)}u)", end,
                ["d0", "d1", "d2", "d5", "d6", "a0", "a1", "a2", "a3", "a4"], "".join(f for f in "zncvx" if f in live.get(end, set("zncvx"))))
    if mn == "movem.l" and op == "(a0)+,d0-d3":
        seq = []
        x = a
        for _ in range(9):
            t = _gl_op(body, x)
            if t is None:
                return None
            seq.append(t)
            x += t[2]
        mi = re.fullmatch(r"#\$([0-9a-f]+),d4", seq[1][1]) if seq[1][0] == "move.l" else None
        if not mi or [t[:2] for t in seq[2:6]] != [("or.l", "d4,d%d" % j) for j in range(4)] or seq[6][:2] != ("movem.l", "d0-d3,(a1)") or seq[7][:2] != ("lea.l", "$10(a1),a1"):
            return None
        r = dbra_to(x - seq[8][2])
        if not r or r[0] != 7 or seq[8][0] != "dbra":
            return None
        return fin(f"mvc_gl_movor(PAGE,R->d,R->a,fl_,0x{int(mi[1], 16):x}u)", r[1], ["d0", "d1", "d2", "d3", "d4", "d7", "a0", "a1"])
    return None


def gl_pace(body, a, end, call):
    """(pre, cost) C expressions of a graphics loop island: `pre` is evaluated before the kernel (the pass count or the start address), `cost` after it (pn_ is the value of pre): the 68000 cycles of all passes"""
    m = re.match(r"mvc_gl_(\w+)\(PAGE,R->d,R->a,fl_,(.*)\)$", call)
    kind, args = m[1], m[2].split(",")
    db_a = max(k_ for k_ in body if k_ < end)       # the loop's last instruction (the dbra or the bhi)
    if kind == "lfill_dbra":
        k = int(args[3].rstrip("u")); cr = args[2]
        db, dx = pc_dbra(db_a)
        return f"(R->d[{cr}]&0xffffu)+1u", f"pn_*({pc_sum(body, a, db_a)}u+{db}u)+{dx}"
    if kind == "lfill_cmp":
        ar = args[1]; xb = db_a
        return f"R->a[{ar}]", f"((R->a[{ar}]-pn_)>>2)*{pc_sum(body, a, xb) + pace_cost(xb)[0]}+(((R->a[{ar}]-pn_)>>2)-1u)*(u32)({pace_cost(xb)[2]})"
    if kind == "rmw":
        cr = args[4]; db, dx = pc_dbra(db_a)
        return f"(R->d[{cr}]&0xffffu)+1u", f"pn_*({pc_sum(body, a, db_a)}u+{db}u)+{dx}"
    if kind == "movor":
        db, dx = pc_dbra(db_a)
        return "(R->d[7]&0xffffu)+1u", f"pn_*({pc_sum(body, a, db_a)}u+{db}u)+{dx}"
    if kind == "tile":
        if args[6] == "0u":      # the inner loop alone
            db, dx = pc_dbra(db_a)
            return "(R->d[5]&0xffffu)+1u", f"pn_*({pc_sum(body, a, db_a)}u+{db}u)+{dx}"
        # outer loop: lea (a2),a4 ; moveq #K,d5 ; inner (K+1 passes) ; lea step(a2),a2 ; dbra d6
        x1 = a + body[a].size; h = x1 + body[x1].size
        x = h
        while True:
            if body[x].mnemonic == "dbra" and cfg.hexval(body[x].op_str.split(",")[-1].strip()) == h:
                break
            x += body[x].size
        dbi, dxi = pc_dbra(x)
        n_in = int(args[7].rstrip("u")) + 1
        xl = x + body[x].size                       # lea step(a2),a2
        dbo, dxo = pc_dbra(db_a)
        blk = pc_sum(body, a, h) + n_in * (pc_sum(body, h, x) + dbi) + dxi + pc_sum(body, xl, db_a) + dbo
        return "(R->d[6]&0xffffu)+1u", f"pn_*{blk}u+{dxo}"
    raise ValueError(kind)


# lane e3fix (docs/notes/lanes/96-e3fix.md): ROM base taint. The census (LIFT_ROMSITES) lists the instructions that read the program ROM in the routes it ran. A lifted instruction that reads ROM through a
# base the routes never reached (the twin 0x1420e of 0x1416a, the partner to point copy: a3 = #$e56c2, the pointer table, the descriptor) is a plain read, and a plain read of a ROM address is the zero page of the
# Saturn memory map (PAGE 0 to 0x3f): a3 = 0, the animation pointer is 0, the facing byte becomes 0xb4, fatal 0xe3 at 0x24e26 (RUNTIME 96). The pass follows, inside one function, which address registers hold a ROM
# address (an immediate or an absolute below 0x400000, lea of one or of a pc relative address, a long read through a ROM based register, a copy, an add of an offset) and gives every instruction that reads
# through such a register the ROM aware read (RDF). It runs after the census list, adds sites only, never removes one. LIFT_ROMTAINT=0 turns it off (the control build of the failing run).
ROMTAINT = _os.environ.get("LIFT_ROMTAINT", "1") != "0"
TAINT_STATS = collections.Counter()
_ABSRX = re.compile(r"^\$([0-9a-f]+)(?:\.[wl])?$")
_REGRX = re.compile(r"^[ad][0-7]$")
_SCC = {"st", "sf", "shi", "sls", "scc", "scs", "sne", "seq", "svc", "svs", "spl", "smi", "sge", "slt", "sgt", "sle"}


def _mem_base(op):
    """The address register an operand reads through, or None (a register, an immediate, an absolute address, a pc relative one)."""
    op = op.strip()
    if op.startswith("#") or _REGRX.match(op) or "(pc" in op:
        return None
    mm = re.search(r"\((a[0-7])\b", op)
    return mm[1] if mm else None


def rom_taint(body, order, succ, entry):
    """Instruction addresses of one function that read memory through an address register that holds a ROM address (see above)."""
    if not order or entry not in body:
        return set()
    st_in = {entry: frozenset()}
    work = [entry]
    sites = set()
    guard = 0
    while work and guard < 200000:
        guard += 1
        a = work.pop()
        i = body[a]
        t = set(st_in[a])
        m0 = i.mnemonic
        m = m0.split(".")[0]
        size = m0.split(".")[1] if "." in m0 else "l"
        ops = split_ops(i.op_str)
        # the operands that are READ: the source of a move or an arithmetic op, both of a compare, the only operand of a test or a read modify write; the destination of a move or a clear is written (ROM is never written)
        if m in ("lea", "pea", "jmp", "jsr"):
            rd_ops = []
        elif m in ("cmp", "cmpa", "cmpi", "cmpm", "btst"):
            rd_ops = ops
        elif len(ops) == 1:
            rd_ops = [] if (m == "clr" or m in _SCC) else ops
        else:
            rd_ops = ops[:1]
        for o in rd_ops:
            b = _mem_base(o)
            if b and b in t:
                sites.add(a)
                break

        def val(o, sz):
            o = o.strip()
            if o.startswith("#"):
                try:
                    return 0x100 <= (num(o[1:]) & 0xffffffff) < 0x400000
                except ValueError:
                    return False
            if _REGRX.match(o):
                return o in t
            b = _mem_base(o)
            if b:
                return sz == "l" and b in t        # a long read through a ROM based register: a pointer in ROM data
            mm = _ABSRX.match(o)
            if mm:
                return sz == "l" and int(mm[1], 16) < 0x400000
            return False

        if m in ("move", "movea") and len(ops) == 2 and _REGRX.match(ops[1]):
            d = ops[1]
            if m == "movea" or size == "l":
                (t.add if val(ops[0], size) else t.discard)(d)
            elif d.startswith("d"):
                t.discard(d)
        elif m == "lea" and len(ops) == 2 and _REGRX.match(ops[1]):
            o = ops[0]
            if "(pc" in o:
                t.add(ops[1])
            else:
                b = _mem_base(o)
                mm = _ABSRX.match(o)
                if (b and b in t) or (mm and int(mm[1], 16) < 0x400000):
                    t.add(ops[1])
                else:
                    t.discard(ops[1])
        elif m in ("adda", "add") and len(ops) == 2 and _REGRX.match(ops[1]):
            if size == "l" and val(ops[0], size):
                t.add(ops[1])
        elif m in ("moveq", "clr", "mulu", "muls", "divu", "divs") and ops and _REGRX.match(ops[-1]):
            t.discard(ops[-1])
        elif m == "exg" and len(ops) == 2:
            x, y = ops[0] in t, ops[1] in t
            (t.add if y else t.discard)(ops[0])
            (t.add if x else t.discard)(ops[1])
        elif m == "movem":
            for o in ops:
                for r_ in re.findall(r"[ad][0-7]", o):
                    t.discard(r_)
        t.difference_update(FAST)       # the fast base registers (a6, a7) only address work RAM by the lifter's rule: never a ROM base, and their reads keep the RDR fast path
        ns = frozenset(t)
        for s_ in succ.get(a, ()):
            if s_ not in body:
                continue
            old = st_in.get(s_)
            if old is None:
                st_in[s_] = ns
                work.append(s_)
            elif not ns <= old:
                st_in[s_] = old | ns
                work.append(s_)
    return sites


def lift(entry, ccret, mode):
    global _CCRET, PACE_ON
    _CCRET = ccret
    PACE_ON = PACE_BASE and (PACE_ONLY is None or entry in PACE_ONLY)
    body, labels, order, succ, live = liveness(entry, ccret)
    fn = Fn(entry)
    code = []
    isl, isl_end, isl_fend, isl_gend, isl_split = {}, {}, {}, {}, set()
    if ISLANDS:
        for a in order:
            if body[a].mnemonic == "movea.l":
                r = island_objcopy(body, live, a)
                if r:
                    isl[a] = ("obj",) + r
                    isl_end[r[1]] = a
                    labels.add(r[1])
                    ISLAND_STATS["objcopy"] += 1
            if body[a].mnemonic == "move.l" and SPRITE_ON:
                r = island_sprite(body, labels, a)
                if r:
                    isl[a] = ("spr", r)
                    isl_end[r] = a
                    labels.add(r)
                    ISLAND_STATS["sprite"] += 1
            if body[a].mnemonic == "move.w":
                r = island_fill2(body, live, a)
                if r:
                    isl[a] = ("fill",) + r
                    if r[4] in body:
                        isl_fend[r[4]] = (a, r[0])
                    else:
                        isl_split.add(r[4])      # the loop's blt is in the next function: the check is made there (below), the island leaves through the tail call
                    labels.add(r[4])
                    ISLAND_STATS["fill2"] += 1
            if GL_ON and a not in isl:
                r = island_gl(body, labels, live, a)
                if r and GL_KINDS and not any(k_ in r[0].split("(")[0] for k_ in GL_KINDS):
                    r = None
                if r:
                    isl[a] = ("gl",) + r
                    isl_gend[r[1]] = (a, r[3])
                    labels.add(r[1])
                    ISLAND_STATS["gl"] += 1
    if ISLANDS and GL_ON and order and body[entry].mnemonic in ("blt.b", "blt.w"):
        # a function that starts with the blt of a split fill loop (0x137e): the loop's exit is its fall through, where the host check compares the loop's result
        t0 = cfg.hexval(body[entry].op_str.replace(" ", ""))
        mini, x_ = {}, t0
        for _ in range(5):
            i_ = cfg.insn(x_)
            if i_ is None:
                break
            mini[x_] = i_
            x_ += i_.size
        r = island_fill2(mini, live, t0) if len(mini) == 5 else None
        nxt_ = entry + body[entry].size
        if r and r[4] == nxt_ and nxt_ in body:
            isl_fend[nxt_] = (t0, r[0])
    taint_sites = rom_taint(body, order, succ, entry) if (ROMTAINT and ROMSITES) else set()
    pgroups = pace_groups(order, body, labels, entry) if PACE_ON else {}
    pregs = pace_regions(order, body, entry) if (PACE_ON and PACE_FORM == 2) else {}
    for k, a in enumerate(order):
        i = body[a]
        m0 = i.mnemonic
        m = m0.split(".")[0]
        sz = {"b": 1, "w": 2, "l": 4}.get(m0.split(".")[1] if "." in m0 else "", None)
        out = set()
        for s in succ[a]:
            out |= live[s] if s in live else EXTLIVE.get(s, set("zncvx"))
        if m == "rts" and entry in ccret:
            out |= CCRET_SET
        lab = f"L{a:x}:;" if a in labels or (a == entry and order[0] != entry) else ""
        stats["insns"] += 1
        try:
            st = emit(fn, a, i, m, sz, out, ccret, entry)
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            unh[m] += 1
            ABORTS.add(a)
            st = f"UNHANDLED(0x{a:x});"
        pace = ""
        if PACE_ON:
            kind, arg = pace_cost(a)[1:]
            if PACE_FORM != 2 and kind == "shreg" and re.match(r"d[0-7],", i.op_str):
                st = f"PACEX(2*({fn.reg(i.op_str.split(',')[0].strip())}&63));" + st
            if PACE_FORM == 2:
                if a in pregs:
                    pace = f"PACEC({pregs[a][0]});"
            elif a in pgroups and pgroups[a]:
                pace = f"{'PACEC' if (PACE_LEVEL < 3 or a in PACE_CHECK) else 'PACE'}({pgroups[a]});"
            st = "@@P@@" + st
        if a in isl and isl[a][0] == "obj":
            _, src, end = isl[a]
            for r_ in ("a0", "a4", "d0", "d1", "d2"):
                fn.reg(r_)
            lo, hi = a, end
            pc_ = ""
            if PACE_ON:       # movea ; (movem tst beq dbra) x n ; (move move) x nonzero entries ; the beq taken (extra) for the zero entries ; the dbra expires once
                x1 = a + body[a].size; x2 = x1 + body[x1].size; x3 = x2 + body[x2].size; x4 = x3 + body[x3].size; x5 = x4 + body[x4].size; x6 = x5 + body[x5].size
                db, dx = pc_dbra(x6)
                pc_ = f",{pace_cost(a)[0] + dx},{pace_cost(x1)[0] + pace_cost(x2)[0] + pace_cost(x3)[0] + db},{pace_cost(x4)[0] + pace_cost(x5)[0]},{pace_cost(x3)[2]}"
            st = f"ISL_OBJCOPY(0x{a:x}u,0x{src:x}u,0x{lo:x}u,0x{hi:x}u,L{end:x}{pc_});" + st
        elif a in isl and isl[a][0] == "spr":
            end = isl[a][1]
            for r_ in ("a1", "a2", "a4", "d0", "d1", "d2", "d4", "d6", "d7"):
                fn.reg(r_)
            pc_ = ""
            if PACE_ON:       # 13 instructions and the dbra a pass, the dbra expires once
                xd = max(k_ for k_ in body if k_ < end)
                db, dx = pc_dbra(xd)
                pc_ = f",{dx},{pc_sum(body, a, xd) + db}"
            st = f"ISL_SPRITE(0x{a:x}u,0x{a:x}u,0x{end:x}u,L{end:x}{pc_});" + st
        elif a in isl and isl[a][0] == "gl":
            _, call, end, regs, fmask = isl[a]
            for r_ in regs:
                fn.reg(r_)
            pc_ = ",0u,0"
            if PACE_ON:
                pre, cost = gl_pace(body, a, end, call)
                pc_ = f",{pre},{cost}"
            st = f"ISL_GL(0x{a:x}u,0x{a:x}u,0x{end:x}u,L{end:x},{call}{pc_});" + st
        elif a in isl:
            _, ar, r0, r1, lm, end = isl[a]
            for r_ in (ar, r0, r1, lm):
                if re.fullmatch(r"[ad][0-7]", r_):
                    fn.reg(r_)
            pc_ = ""
            if PACE_ON:       # move.w move.w cmpa.l blt a: a pass is the three and the blt not taken, the blt taken (extra) for all passes but the last
                xb = a
                for _ in range(3):
                    xb += (body[xb] if xb in body else cfg.insn(xb)).size
                pc_ = f",{pc_sum(body, a, xb) + pace_cost(xb)[0]},{pace_cost(xb)[2]}"
            st = f"ISL_FILL2(0x{a:x}u,{ar},{r0},{r1},{lm},0x{a:x}u,0x{end:x}u,L{end:x}{pc_});" + st
        if a in isl_end:
            st = (f"ISL_SVERIFY(0x{isl_end[a]:x}u);" if isl[isl_end[a]][0] == "spr" else f"ISL_VERIFY(0x{isl_end[a]:x}u);") + st
        gpre = ""
        if a in isl_gend:     # before P(): a golden interrupt landing at the loop's end runs its handler first, which writes work RAM
            gpre = f"ISL_GVERIFY(0x{isl_gend[a][0]:x}u,{sum(1 << q for q, f_ in enumerate('zncvx') if f_ in isl_gend[a][1])});"
        if a in isl_fend:
            st = f"ISL_FVERIFY(0x{isl_fend[a][0]:x}u,{isl_fend[a][1]});" + st
        if a in ROMSITES or a in taint_sites:
            st = re.sub(r"\bRD(8|16|32)\(", lambda m_: "RDF" + m_[1] + "(", st)
            if a not in ROMSITES and "RDF" in st:
                TAINT_STATS["sites"] += 1
                TAINT_STATS["fn:%x" % entry] += 1
        elif a in ROMCOLD:
            # lane romclass (98): the plain data reads of code that ran in none of the 104 census routes are ROM aware through an out of line helper (RDC, rt.c mvc_rdc8/16/32: the RDF rule, a call instead of two inline paths): no cost where it never runs, the size of a call
            st = re.sub(r"\bRD(8|16|32)\(", lambda m_: "RDC" + m_[1] + "(", st)
            if "RDC" in st:
                TAINT_STATS["cold"] += 1
        st = st.replace("@@P@@", pace)
        code.append(f"{lab}{gpre}P(0x{a:x}u);{{{st}}}")
        nxt = a + i.size
        if nxt not in body and succ[a] and nxt in succ[a]:
            code.append((f"L{nxt:x}:;" if nxt in isl_split else "") + f"{{{ccout(nxt)}f_{nxt:x}();return;}}")
        elif nxt in body and succ[a] and nxt in succ[a] and (k + 1 >= len(order) or order[k + 1] != nxt):
            # the next instruction in address order is not the fall-through: two decodings of the same bytes overlap (a jump table or data
            # read as code beside the real code). Falling into the other decoding was a lifter bug (hostcheck2, 0xb473e); jump to the real one.
            code.append(f"goto L{nxt:x};")
            labels.add(nxt)
    if order and order[0] != entry:
        code.insert(0, f"goto L{entry:x};")
    if live.get(entry):
        code.insert(0, "{" + ("".join(f"f{f}=R->cc{f};" for f in "zncvx" if f in live[entry]) if CCMASK & 4 else "CCAFTER();") + "}")
    return fn, code


def call(fn, t):
    return f"f_{t:x}();"


def retpush(fn, nxt):
    """Return-address push and pop around a non-tail call (LIFT_RET=1): the callee sees the 68000 stack, and the stack bytes equal the board's."""
    if not RETPUSH:
        return "", ""
    fn.reg("a7")
    return f"a7-=4;WR32(a7,0x{nxt:x}u);", "a7+=4;"


def emit(fn, a, i, m, sz, live, ccret, entry):
    ops = split_ops(i.op_str)
    nxt = a + i.size
    if m in ("rte", "rtr"):
        ABORTS.add(a)
        return "RTE();"
    if m == "rts":
        return "CCOUT();return;" if entry in ccret and m == "rts" else "return;"
    if m == "nop":
        return ""
    if m == "bra":
        t = cfg.hexval(ops[0])
        return f"goto L{t:x};" if t in fn_body_targets(entry) else f"{ccout(t)}f_{t:x}();return;"
    if m[0] == "b" and m[1:] in FLAGS_OF:
        t = cfg.hexval(ops[0])
        go = f"goto L{t:x};" if t in fn_body_targets(entry) else f"{{{ccout(t)}f_{t:x}();return;}}"
        if PACE_ON:
            kind, arg = pace_cost(a)[1:]
            if kind == "bcc" and arg and PACE_FORM != 2 and not PACE_BCC_AVG:
                go = f"{{PACEX({arg});{go}}}"
        return f"if({COND[m[1:]]}){go}"
    if m.startswith("db"):
        t = cfg.hexval(ops[1])
        r = fn.reg(ops[0])
        go = f"goto L{t:x};" if t in fn_body_targets(entry) else f"{{{ccout(t)}f_{t:x}();return;}}"
        c = COND[m[2:]]
        if PACE_ON and PACE_FORM != 2:
            kind, arg = pace_cost(a)[1:]
            ex = arg[1] if kind == "dbcc" else 0
            tr = arg[0] if kind == "dbcc" and arg[0] else 0
            return f"if(!{c}){{{r}=({r}&0xffff0000u)|(u16)({r}-1);if((u16){r}!=0xffff){go}PACEX({ex});}}" + (f"else PACEX({tr});" if tr else "")
        return f"if(!{c}){{{r}=({r}&0xffff0000u)|(u16)({r}-1);if((u16){r}!=0xffff){go}}}"
    if m in ("jsr", "bsr", "jmp"):
        tail = m == "jmp"
        pc = re.search(r"\$([0-9a-f]+)\(pc,\s*([da][0-7])", i.op_str)
        if pc and int(pc[1], 16) in TABLES:
            t0 = int(pc[1], 16)
            ix = fn.reg(pc[2])
            cases = []
            seen_off = set()
            offs = []
            slots = cfg.table_bra_slots(t0)
            bra_tab = bool(slots) and [t for _, t in slots] == list(TABLES[t0])
            if bra_tab:      # a table of branch instructions: the index register is a byte offset into it
                offs = slots
            else:                       # word offsets: the register already holds target minus table start
                offs = [(t - t0, t) for t in TABLES[t0]]
            for off, t in offs:
                if off in seen_off:
                    continue
                seen_off.add(off)
                if tail:
                    go = f"goto L{t:x};" if t in fn_body_targets(entry) else f"{ccout(t)}f_{t:x}();return;"
                else:
                    go = f"f_{t:x}();break;"
                if bra_tab:      # the branch slot is an instruction the board executes: keep its interrupt point (hostcheck2, IRQ 56612 landed at 0xca4a6)
                    go = f"P(0x{t0 + off:x}u);" + (f"PACEX({pace_cost(t0 + off)[0]});" if PACE_ON and PACE_FORM != 2 else "") + go
                cases.append(f"case {off}:{go}")
            pu, po = ("", "") if tail else retpush(fn, nxt)
            return pu + f"switch((s16){ix}){{{''.join(cases)}default:BADJUMP(0x{a:x});}}" + po + ("" if tail else CCIN(live))
        t = cfg.hexval(ops[0]) if re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", ops[0]) else None
        if t is not None:
            if tail:
                return ccout(t) + call(fn, t) + "return;"
            pu, po = retpush(fn, nxt)
            return (ccout(t) if t in FLAGIN else "") + pu + call(fn, t) + po + CCIN(live)
        stats["indirect_calls"] += 1
        o = Operand(fn, ops[0].replace("(a", "(a"), 4) if False else None
        rr = re.fullmatch(r"\(a([0-7])\)", ops[0])
        pu, po = ("", "") if tail else retpush(fn, nxt)
        if rr:
            return "CCOUT();" + pu + f"DISPATCH(0x{a:x},{fn.reg(f'a{rr[1]}')});" + po + CCIN(live) + ("return;" if tail else "")
        o = Operand(fn, ops[0], 4)
        return "".join(o.pre) + "CCOUT();" + pu + f"DISPATCH(0x{a:x},{o.addr});" + po + CCIN(live) + ("return;" if tail else "")
    if m == "trap":
        return f"f_trap{num(ops[0][1:])}(0x{nxt:x}u);" + CCIN(live)
    if m == "movem":
        return emit_movem(fn, i, ops, sz)
    if m == "lea":
        s = Operand(fn, ops[0], 4)
        return "".join(s.pre) + f"{fn.reg(ops[1])}={s.addr};"
    if m == "pea":
        s = Operand(fn, ops[0], 4)
        return "".join(s.pre) + f"a7-=4;WR32(a7,{s.addr});" if fn.reg("a7") else ""
    if m == "swap":
        r = fn.reg(ops[0])
        return f"{r}=({r}<<16)|({r}>>16);" + fl_nz(live, 4, r)
    if m == "exg":
        r0, r1 = fn.reg(ops[0]), fn.reg(ops[1])
        return f"{{u32 t={r0};{r0}={r1};{r1}=t;}}"
    if m == "ext":
        r = fn.reg(ops[0])
        if sz == 2:
            return reg_write(fn, r, 2, f"(s16)(s8){r}") + fl_nz(live, 2, r)
        return f"{r}=(u32)(s32)(s16){r};" + fl_nz(live, 4, r)
    if m == "move" and ops[1] == "ccr" and ops[0][0] == "#":
        k = num(ops[0][1:])
        return "".join(f"{f}={(k >> b) & 1};" for f, b in (("fc", 0), ("fv", 1), ("fz", 2), ("fn", 3), ("fx", 4)))
    if m in ("moveq", "move", "movea"):
        if m == "move" and ops[1] == "sr" and ops[0][0] == "#":      # the only SR write the kernel needs to see: the interrupt mask
            return f"f_setsr(0x{num(ops[0][1:]) & 0xffff:x});"
        if "sr" in ops or "ccr" in ops or "usp" in ops:
            stats["sr_ops"] += 1
            ABORTS.add(a)
            return "SYSREG();"
        if m == "moveq":
            s, sz = None, 4
            q = num(ops[0][1:]) & 0xff
            v = f"0x{(q - 256 if q >= 128 else q) & 0xffffffff:x}u"
            return reg_write(fn, fn.reg(ops[1]), 4, v) + fl_nz(live, 4, ops[1])
        s = Operand(fn, ops[0], sz)
        d = Operand(fn, ops[1], sz)
        v = s.read() if ops[1][0] != "a" else f"(s32)({ST[sz]})({s.read()})"
        if m == "movea" or re.fullmatch(r"a[0-7]", ops[1]):
            return "".join(s.pre) + (f"{fn.reg(ops[1])}=(u32)(s32)({ST[sz]})({s.read()});")
        return "".join(s.pre) + f"{{{CT[sz]} v={s.read()};" + "".join(d.pre) + d.write("v") + fl_nz(live, sz, "v") + "}"
    if m == "clr":
        d = Operand(fn, ops[0], sz)
        return "".join(d.pre) + d.write("0") + (("fz=1;fn=0;fc=0;fv=0;" if live else ""))
    if m == "tst":
        s = Operand(fn, ops[0], sz)
        return "".join(s.pre) + f"{{{CT[sz]} v={s.read()};" + fl_nz(live, sz, "v") + "}"
    if m in ("and", "andi", "or", "ori", "eor", "eori"):
        if "ccr" in ops:  # the condition codes are real state: abcd/sbcd/addx read X
            k = num(ops[0][1:])
            return "".join(f"{f}={ {'a': f'{f}&&{(k >> b) & 1}', 'o': f'{f}||{(k >> b) & 1}', 'e': f'(!!{f})^{(k >> b) & 1}'}[m[0]] };" for f, b in (("fc", 0), ("fv", 1), ("fz", 2), ("fn", 3), ("fx", 4)))
        if "sr" in ops or "ccr" in ops:
            stats["sr_ops"] += 1
            ABORTS.add(a)
            return "SYSREG();"
        s = Operand(fn, ops[0], sz)
        d = Operand(fn, ops[1], sz)
        op = {"a": "&", "o": "|", "e": "^"}[m[0]]
        return "".join(s.pre) + f"{{{CT[sz]} s={s.read()};" + "".join(d.pre) + f"{CT[sz]} v={d.read()}{op}s;" + d.write("v") + fl_nz(live, sz, "v") + "}"
    if m == "not":
        d = Operand(fn, ops[0], sz)
        return "".join(d.pre) + f"{{{CT[sz]} v=~{d.read()};" + d.write("v") + fl_nz(live, sz, "v") + "}"
    if m in ("add", "addi", "addq", "sub", "subi", "subq", "cmp", "cmpi", "cmpa", "adda", "suba"):
        return emit_arith(fn, m, sz, ops, live)
    if m == "neg":
        d = Operand(fn, ops[0], sz)
        return "".join(d.pre) + f"{{{CT[sz]} s={d.read()};{CT[sz]} v=({CT[sz]})(0-s);" + d.write("v") + fl_nz(live, sz, "v") + \
            ("fc=s!=0;fx=fc;" if live & set("cx") else "") + ("fv=(s&v)>>" + str(sz * 8 - 1) + ";" if "v" in live else "") + "}"
    if m in ("lsl", "lsr", "asl", "asr", "rol", "ror", "roxl", "roxr"):
        return emit_shift(fn, m, sz, ops, live)
    if m in ("mulu", "muls"):
        s = Operand(fn, ops[0], 2)
        r = fn.reg(ops[1])
        t = "u32)(u16" if m == "mulu" else "s32)(s16"
        if PACE_ON and PACE_FORM != 2:
            return "".join(s.pre) + f"{{u32 sv_={s.read()};PACEX(pace_{m}(sv_));{r}=(u32)(({t})({r})*({t})(sv_));}}" + fl_nz(live, 4, r)
        return "".join(s.pre) + f"{r}=(u32)(({t})({r})*({t})({s.read()}));" + fl_nz(live, 4, r)
    if m in ("divu", "divs"):
        s = Operand(fn, ops[0], 2)
        r = fn.reg(ops[1])
        if PACE_ON and PACE_FORM != 2:
            return "".join(s.pre) + f"{{int ov=0;u32 sv_={s.read()};PACEX(pace_{m}({r},sv_));{r}=f_div{m[3]}({r},sv_,&ov);fv=ov;fc=0;if(ov){{fn=1;fz=0;}}else{{fz=(u16){r}==0;fn=(s16){r}<0;}}}}"
        return "".join(s.pre) + f"{{int ov=0;{r}=f_div{m[3]}({r},{s.read()},&ov);fv=ov;fc=0;if(ov){{fn=1;fz=0;}}else{{fz=(u16){r}==0;fn=(s16){r}<0;}}}}"
    if m in ("btst", "bset", "bclr", "bchg"):
        isreg = re.fullmatch(r"d[0-7]", ops[1]) is not None
        w = 4 if isreg else 1
        d = Operand(fn, ops[1], w)
        bit = f"({num(ops[0][1:])}&{w * 8 - 1})" if ops[0].startswith("#") else f"({fn.reg(ops[0])}&{w * 8 - 1})"
        act = {"btst": "", "bset": d.write(f"v|(1u<<{bit})"), "bclr": d.write(f"v&~(1u<<{bit})"), "bchg": d.write(f"v^(1u<<{bit})")}[m]
        return "".join(d.pre) + f"{{{CT[w]} v={d.read()};" + ("fz=!((v>>" + bit + ")&1);" if "z" in live else "") + act + "}"
    if m[0] == "s" and m[1:] in COND:
        d = Operand(fn, ops[0], 1)
        return "".join(d.pre) + d.write(f"({COND[m[1:]]})?0xff:0")
    if m in ("addx", "subx"):
        s = Operand(fn, ops[0], sz)
        d = Operand(fn, ops[1], sz)
        op = "+" if m == "addx" else "-"
        return "".join(s.pre + d.pre) + f"{{{CT[sz]} s={s.read()},o={d.read()},v=o{op}s{op}fx;" + d.write("v") + \
            ("if(v)fz=0;fn=(" + ST[sz] + ")v<0;" if live else "") + ("{int ox=fx;fx=fc=CARRY" + op.replace("+", "A").replace("-", "S") + "(o,s,v,ox);}") + (f"fv=(({ST[sz]})((o^s)&(o^v)))<0;" if m == "subx" else f"fv=(({ST[sz]})((o^v)&(s^v)))<0;") + "}"
    if m == "movep":
        tomem = ops[0][0] == "d"
        mm = re.fullmatch(r"(-?\$[0-9a-f]+)?\(a([0-7])\)", ops[1] if tomem else ops[0])
        if not mm:
            raise ValueError(m)
        disp = num(mm[1]) if mm[1] else 0
        b = fn.reg("a" + mm[2])
        r = fn.reg(ops[0] if tomem else ops[1])
        parts = []
        for k in range(sz):
            sh = (sz - 1 - k) * 8
            ad = f"({b}+({disp + 2 * k}))"
            parts.append(f"WR8({ad},(u8)({r}>>{sh}));" if tomem else f"v|=(u32)RD8({ad})<<{sh};")
        if tomem:
            return "".join(parts)
        return "{u32 v=0;" + "".join(parts) + reg_write(fn, r, sz, "v") + "}"
    if m == "negx":
        d = Operand(fn, ops[0], sz)
        return "".join(d.pre) + f"{{{CT[sz]} s={d.read()},v=({CT[sz]})(0-s-fx);" + d.write("v") + "if(v)fz=0;" + f"fn=({ST[sz]})v<0;fv=(({ST[sz]})(s&v))<0;fc=fx=(s|fx)!=0;}}"
    if m in ("abcd", "sbcd"):
        s = Operand(fn, ops[0], 1)
        d = Operand(fn, ops[1], 1)
        h = "f_abcd" if m == "abcd" else "f_sbcd"
        return "".join(s.pre + d.pre) + f"{{u32 v={h}({d.read()},{s.read()},&fx,&fn,&fv);" + d.write("v") + "if((u8)v)fz=0;fc=fx;}"
    if m == "nbcd":
        d = Operand(fn, ops[0], 1)
        return "".join(d.pre) + f"{{u32 v=f_nbcd({d.read()},&fx,&fn,&fv);" + d.write("v") + "if((u8)v)fz=0;fc=fx;}"
    if m == "cmpm":
        s = Operand(fn, ops[0], sz)
        d = Operand(fn, ops[1], sz)
        t, st = CT[sz], ST[sz]
        return "".join(s.pre + d.pre) + f"{{{t} s={s.read()},o={d.read()},v=({t})(o-s);" + fl_nz(live, sz, "v") + ("fc=o<s;" if "c" in live else "") + \
            (f"fv=(({st})((o^s)&(o^v)))<0;" if "v" in live else "") + "}"
    raise ValueError(m)


CCMASK = int(_os.environ.get("LIFT_CCMASK", "0"))      # flag hand-over of only the flags the receiver reads (runtime lane 4), bit 1: stores before tails and calls, bit 2: loads after calls, bit 4: loads at entry; default 0 = all five


_LIVE_OK = {}
_CCRET = set()      # the flag-returning functions of the build (set by lift): a flag-returning target passes the flags through to its caller, which its own flag-in set (computed without that) does not show


def _live_ok(t):
    """A target whose liveness cannot be computed (undecodable code) is treated as reading every flag."""
    if t not in _LIVE_OK:
        try:
            liveness(t, set())
            _LIVE_OK[t] = True
        except Exception:
            _LIVE_OK[t] = False
    return _LIVE_OK[t]


def ccout(t=None):
    """Statement storing the flags the code at address t reads at its entry (t None, an unknown or native target: all five)."""
    if not CCMASK & 1:
        return "CCOUT();"
    m = set("zncvx") if (t is None or t not in FUNCS or t in NATIVE or not _live_ok(t)) else EXTLIVE.get(t, set()) | (CCRET_SET if t in _CCRET else set())
    m = m | {"x"} if m else m    # X is not in the flag hand-over sets (CCRET_SET) but the all-flags store carried it across calls: keep it whenever anything is handed over
    return "".join(f"R->cc{f}=f{f};" for f in "zncvx" if f in m)


def CCIN(live):
    if not CCMASK & 2:
        return "CCAFTER();" if live & {"z", "n", "c", "v"} else ""
    return "".join(f"f{f}=R->cc{f};" for f in "zncvx" if f in live) if live & {"z", "n", "c", "v"} else ""


def fl_nz(live, sz, v):
    out = nz(sz, v) if live & {"z", "n"} else ""
    if "c" in live:
        out += "fc=0;"
    if "v" in live:
        out += "fv=0;"
    return out


def emit_arith(fn, m, sz, ops, live):
    s = Operand(fn, ops[0], sz)
    d = Operand(fn, ops[1], sz if not re.fullmatch(r"a[0-7]", ops[1]) else 4)
    toa = re.fullmatch(r"a[0-7]", ops[1]) is not None
    sub = m[0] != "a"
    pre = "".join(s.pre) + "".join(d.pre)
    if toa:
        ext = f"(u32)(s32)({ST[sz]})({s.read()})"
        r = fn.reg(ops[1])
        if m.startswith("cmp"):
            c = f"{{u32 s={ext},o={r},v=o-s;" + fl_nz(live, 4, "v") + \
                ("fc=o<s;" if "c" in live else "") + ("fv=(s32)((o^s)&(o^v))<0;" if "v" in live else "") + "}"
            return pre + c
        return pre + f"{r}{'-' if sub else '+'}={ext};"
    t, st = CT[sz], ST[sz]
    b = sz * 8 - 1
    body = f"{{{t} s={s.read()},o={d.read()},v=({t})(o{'-' if sub else '+'}s);"
    if not m.startswith("cmp"):
        body += d.write("v")
    body += fl_nz(live, sz, "v")
    if live & {"c", "x"}:
        body += ("fc=o<s;" if sub else "fc=v<o;")
        if not m.startswith("cmp"):
            body += "fx=fc;"
    if "v" in live:
        body += (f"fv=(({st})((o^s)&(o^v)))<0;" if sub else f"fv=(({st})((o^v)&(s^v)))<0;")
    return pre + body + "}"


def emit_shift(fn, m, sz, ops, live):
    if len(ops) == 1:
        d = Operand(fn, ops[0], 2)
        n = "1"
        sz = 2
    else:
        d = Operand(fn, ops[1], sz)
        n = str(num(ops[0][1:])) if ops[0].startswith("#") else f"({fn.reg(ops[0])}&63)"
    t, st = CT[sz], ST[sz]
    bits = sz * 8
    e = {"lsl": f"SHL{bits}(o,n)", "lsr": f"SHR{bits}(o,n)", "asl": f"SHL{bits}(o,n)", "asr": f"ASR{bits}(o,n)",
         "rol": f"ROL{bits}(o,n)", "ror": f"ROR{bits}(o,n)", "roxl": f"ROXL{bits}(o,n)", "roxr": f"ROXR{bits}(o,n)"}[m]
    out = "".join(d.pre) + f"{{{t} o={d.read()};int n={n};{t} v={e};" + d.write("v") + fl_nz(live, sz, "v")
    if m in ("rol", "ror"):
        if "c" in live:
            out += f"fc=n?(v>>{'0' if m == 'rol' else bits - 1})&1:0;"
    elif m in ("roxl", "roxr"):
        out += "fc=fx;"
    elif live & {"c", "x"}:
        if m[-1] == "l":
            out += f"if(n){{fc=n<={bits}?(o>>({bits}-n))&1:0;fx=fc;}}else fc=0;"
        elif m == "lsr":
            out += f"if(n){{fc=n<={bits}?(o>>(n-1))&1:0;fx=fc;}}else fc=0;"
        else:
            out += f"if(n){{fc=n<{bits}?(o>>(n-1))&1:(({ST[sz]})o<0);fx=fc;}}else fc=0;"
    if m == "asl" and "v" in live:
        out += f"{{int k;fv=0;for(k=1;k<=n&&k<={bits};k++)if(((o>>({bits}-1))^(o>>({bits}-1-k)))&1){{fv=1;break;}}if(n>={bits}&&o)fv=1;}}"
    return out + "}"


def emit_movem(fn, i, ops, sz):
    mask, mem, load = (ops[1], ops[0], True) if re.match(r"[da][0-7]", ops[1]) else (ops[0], ops[1], False)
    regs = []
    for part in mask.split("/"):
        m = re.fullmatch(r"([da])([0-7])(?:-[da]([0-7]))?", part)
        if not m:
            raise ValueError("movem")
        for k in range(int(m[2]), int(m[3] or m[2]) + 1):
            regs.append(f"{m[1]}{k}")
    pre = re.fullmatch(r"-\(a([0-7])\)", mem)
    post = re.fullmatch(r"\(a([0-7])\)\+", mem)
    out = []
    if pre:
        r = fn.reg(f"a{pre[1]}")
        out.append(f"{{u32 p={r},b={r};")
        for x in reversed(regs):
            fn.reg(x)
            val = "b" if x == r else x
            out.append(f"p-={sz};WR{sz * 8}(p,({CT[sz]}){val});")
        out.append(f"{r}=p;}}")
    elif post:
        r = fn.reg(f"a{post[1]}")
        out.append(f"{{u32 p={r};")
        for x in regs:
            fn.reg(x)
            v = f"RD{sz * 8}(p)"
            out.append(f"{x}=(u32)(s32)({ST[sz]}){v};p+={sz};" if sz == 2 else f"{x}={v};p+={sz};")
        out.append(f"{r}=p;}}")
    else:
        o = Operand(fn, mem, sz)
        out.append(f"{{u32 p={o.addr};")
        for x in regs:
            fn.reg(x)
            if load:
                v = f"RD{sz * 8}(p)"
                out.append(f"{x}=(u32)(s32)({ST[sz]}){v};p+={sz};" if sz == 2 else f"{x}={v};p+={sz};")
            else:
                out.append(f"WR{sz * 8}(p,({CT[sz]}){x});p+={sz};")
        out.append("}")
    return "".join(out)


_targets = {}


def fn_body_targets(entry):
    if entry not in _targets:
        body, labels = collect(entry)
        _targets[entry] = {t for t in labels if t in body}
    return _targets[entry]


def cc_return_set():
    """Functions whose rts must hand the 68000 flags back to the caller: a function is flag-returning when some call site to it (direct, or a
    computed call resolved to it) has flags live after the call, by the same liveness as the lifter uses, or when a flag-returning function
    reaches it by a tail (fall-through, bra, jmp, computed jmp). Fixed point, because liveness at a flag-returning rts feeds the callers.
    LIFT_CCALL=1 makes every function flag-returning (a conservative oracle build used to check this analysis)."""
    if _os.environ.get("LIFT_CCALL") == "1":
        return set(FUNCS)
    calls, tails = {}, {}
    for f in sorted(FUNCS):
        if f in NATIVE:
            continue
        try:
            body, _ = collect(f)
        except Exception:
            continue
        cs, ts = [], set()
        for a2, i2 in body.items():
            m2 = i2.mnemonic.split(".")[0]
            n2 = a2 + i2.size
            if m2 in ("jsr", "bsr"):
                t = cfg.hexval(i2.op_str) if re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", i2.op_str.strip()) else None
                tg = [t] if t is not None else (indirect_targets(a2, i2) if m2 == "jsr" else [])
                pc2 = re.search(r"\$([0-9a-f]+)\(pc,", i2.op_str)
                if t is None and pc2 and int(pc2[1], 16) in TABLES:    # jsr T(pc,dn): the targets of the pc-relative table (lifted as a switch of calls)
                    tg = list(TABLES[int(pc2[1], 16)])
                if tg:
                    cs.append((a2, n2, tg))
            if m2 not in ("bra", "jmp", "rts", "rte", "rtr", "stop") and n2 not in body and n2 in FUNCS:
                ts.add(n2)
            if m2 == "jmp":
                pc = re.search(r"\$([0-9a-f]+)\(pc,", i2.op_str)
                if pc:
                    ts |= {t2 for t2 in TABLES.get(int(pc[1], 16), []) if t2 in FUNCS and t2 not in body}
                elif re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", i2.op_str.strip()):
                    t2 = cfg.hexval(i2.op_str)
                    if t2 in FUNCS and t2 not in body:
                        ts.add(t2)
                else:
                    ts |= {t2 for t2 in indirect_targets(a2, i2) if t2 in FUNCS and t2 not in body}
            elif m2 == "bra" or (m2[0] == "b" and m2[1:] in FLAGS_OF) or m2.startswith("db"):
                try:
                    t2 = cfg.hexval(i2.op_str.split(",")[-1])
                except Exception:
                    continue
                if t2 in FUNCS and t2 not in body:
                    ts.add(t2)
        if cs:
            calls[f] = cs
        tails[f] = ts
    out = set()

    def close():
        work = list(out)
        while work:
            for t2 in tails.get(work.pop(), ()):
                if t2 not in out:
                    out.add(t2)
                    work.append(t2)
    for _ in range(30):
        n0 = len(out)
        for f, cs in calls.items():
            try:
                body, labels, order, succ, live = liveness(f, out)
            except Exception:
                continue
            for a2, n2, tg in cs:
                if a2 in body and (live.get(n2) if n2 in live else set("zncvx")) & {"z", "n", "c", "v"}:
                    out.update(t for t in tg if t in FUNCS)
        close()
        if len(out) == n0:
            break
    return out


HEADER = """typedef unsigned char u8;typedef unsigned short u16;typedef unsigned int u32;
typedef signed char s8;typedef short s16;typedef int s32;
#ifdef LIFT_PACE
#include "mvc_pace.h"
#ifdef HOST
extern void pace_blk(u32 n);extern void pace_nc(u32 n);extern void pace_x(u32 n);
#define PACEC(n) pace_blk(n)
#define PACE(n) pace_nc(n)
#define PACEX(n) pace_x((u32)(s32)(n))
extern void pace_xi(u32 n);
#define PACEXI(n) pace_xi((u32)(s32)(n))
#else
#ifdef SAT_PACE_SLACK
register s32 sat_pace_used asm("r13");extern void sat_pace_hold(void);
#define PACEC(n) do{if(sat_pace_used>=0)sat_pace_hold();sat_pace_used+=(n);}while(0)
#else
register u32 sat_pace_used asm("r13");extern volatile u32 sat_pace_grant;extern void sat_pace_hold(void);
#define PACEC(n) do{if((s32)(sat_pace_used-sat_pace_grant)>=0)sat_pace_hold();sat_pace_used+=(n);}while(0)
#endif
#define PACE(n) (sat_pace_used+=(n))
#define PACEX(n) (sat_pace_used+=(u32)(s32)(n))
#define PACEXI(n) PACEX(n)
#endif
#else
#define PACEC(n)
#define PACE(n)
#define PACEX(n)
#define PACEXI(n)
#endif
typedef struct{u32 d[8];u32 a[8];u32 ccz,ccn,ccc,ccv,ccx;}Cpu;
#ifdef HOST
extern Cpu *R;
extern u8 *PAGE[256];
extern u8 RAMB[];extern u8 ROMB[];extern u8 *OPB;
#ifdef PREEMPT
extern u32 irq_pc;extern void irq_check(u32);
extern int p_watch;
#define P(a) do{if((a)==irq_pc||p_watch)irq_check(a);}while(0)
#define PWB(a,wb) do{if((a)==irq_pc||p_watch){wb;}}while(0)
#else
#define P(a)
#define PWB(a,wb)
#endif
static inline u32 be16r(const volatile u8*p){return (u32)p[0]<<8|p[1];}
static inline u32 be32r(const volatile u8*p){return (u32)p[0]<<24|(u32)p[1]<<16|(u32)p[2]<<8|p[3];}
static inline void be16w(volatile u8*p,u32 v){p[0]=v>>8;p[1]=v;}
static inline void be32w(volatile u8*p,u32 v){p[0]=v>>24;p[1]=v>>16;p[2]=v>>8;p[3]=v;}
#define PB(a) (PAGE[((u32)(a)>>16)&0xff]+((u32)(a)&0xffff))
#define RAM8(o) (RAMB[o])
#define RAM16(o) ((u16)be16r(RAMB+(o)))
#define RAM32(o) be32r(RAMB+(o))
#define RAMW8(o,v) (RAMB[o]=(v))
#define RAMW16(o,v) be16w(RAMB+(o),(v))
#define RAMW32(o,v) be32w(RAMB+(o),(v))
#define OP8(a) (OPB[(u32)(a)&0x3fffff])
#define OP16(a) ((u16)be16r(OPB+((u32)(a)&0x3fffff)))
#define OP32(a) be32r(OPB+((u32)(a)&0x3fffff))
#define ROM8(o) (ROMB[o])
#define ROM16(o) ((u16)be16r(ROMB+(o)))
#define ROM32(o) be32r(ROMB+(o))
extern u8 IOPG[256];extern u32 IOR8(u32),IOR16(u32),IOR32(u32);extern void IOW8(u32,u32),IOW16(u32,u32),IOW32(u32,u32);
#define ISIO(a) (IOPG[((u32)(a)>>16)&0xff])
#define RD8(a) (ISIO(a)?(u8)IOR8((u32)(a)):*PB(a))
#define RD16(a) (ISIO(a)?(u16)IOR16((u32)(a)):(u16)be16r(PB(a)))
#define RD32(a) (ISIO(a)?IOR32((u32)(a)):be32r(PB(a)))
#define WR8(a,v) do{if(ISIO(a))IOW8((u32)(a),(v));else *PB(a)=(v);}while(0)
#define WR16(a,v) do{if(ISIO(a))IOW16((u32)(a),(v));else be16w(PB(a),(v));}while(0)
#define WR32(a,v) do{if(ISIO(a))IOW32((u32)(a),(v));else be32w(PB(a),(v));}while(0)
#ifdef BCEN
/* byte census of the program ROM data view (runtime lane memory): every read of an address below 0x400000 is recorded by bcen() in host_kernel.c */
extern void bcen(u32 a,int n);
extern void bcop(u32 a,int n);
extern u32 bc_pc;
#ifdef PREEMPT
#undef P
#define P(a) do{bc_pc=(a);if((a)==irq_pc||p_watch)irq_check(a);}while(0)
#endif
#undef OP8
#undef OP16
#undef OP32
#define OP8(a) (bcop((u32)(a),1),OPB[(u32)(a)&0x3fffff])
#define OP16(a) (bcop((u32)(a),2),(u16)be16r(OPB+((u32)(a)&0x3fffff)))
#define OP32(a) (bcop((u32)(a),4),be32r(OPB+((u32)(a)&0x3fffff)))
#undef ROM8
#undef ROM16
#undef ROM32
#define ROM8(o) (bcen((u32)(o),1),ROMB[o])
#define ROM16(o) (bcen((u32)(o),2),(u16)be16r(ROMB+(o)))
#define ROM32(o) (bcen((u32)(o),4),be32r(ROMB+(o)))
#ifdef ROMFINE
extern void bcnon(u32 a);
#define BCR(a,n) bcnon((u32)(a))
#else
#define BCR(a,n) bcen((u32)(a),(n))
#endif
#undef RD8
#undef RD16
#undef RD32
#define RD8(a) (BCR(a,1),(ISIO(a)?(u8)IOR8((u32)(a)):*PB(a)))
#define RD16(a) (BCR(a,2),(ISIO(a)?(u16)IOR16((u32)(a)):(u16)be16r(PB(a))))
#define RD32(a) (BCR(a,4),(ISIO(a)?IOR32((u32)(a)):be32r(PB(a))))
#endif
#else
register Cpu *R __asm__("r14");
extern u8 *PAGE[256];
extern u8 RAMB[];extern u8 ROMB[];extern u8 *OPB;
#ifdef PREEMPT
extern u32 irq_pc;extern void irq_check(u32);
extern int p_watch;
#define P(a) do{if((a)==irq_pc||p_watch)irq_check(a);}while(0)
#define PWB(a,wb) do{if((a)==irq_pc||p_watch){wb;}}while(0)
#else
#define P(a)
#define PWB(a,wb)
#endif
#define RAM8(o) (*(volatile u8*)(RAMB+(o)))
#define RAM16(o) (*(volatile u16*)(RAMB+(o)))
#define RAM32(o) (*(volatile u32*)(RAMB+(o)))
#define OP8(a) (OPB[(u32)(a)&0x3fffff])
#define OP16(a) (*(const u16*)(OPB+((u32)(a)&0x3fffff)))
#define OP32(a) (*(const u32*)(OPB+((u32)(a)&0x3fffff)))
#define ROM8(o) (*(const u8*)(ROMB+(o)))
#define ROM16(o) (*(const u16*)(ROMB+(o)))
#define ROM32(o) (*(const u32*)(ROMB+(o)))
#define PA(t,a) ((t*)(PAGE[((a)>>16)&0xff]+((a)&0xffff)))
#ifdef LIFT_FLAT_BOUND
#undef PA
extern u8 FLAT[];
#define PA(t,a) ((t*)(FLAT+((u32)(a)&0xffffff)))   /* optimistic bound only: one add per access, no page lookup */
#endif
#define RD8(a) (*PA(volatile u8,(u32)(a)))
#define RD16(a) (*PA(volatile u16,(u32)(a)))
#define RD32(a) (*PA(volatile u32,(u32)(a)))
#define WR8(a,v) (*PA(volatile u8,(u32)(a))=(v))
#define WR16(a,v) (*PA(volatile u16,(u32)(a))=(v))
#define WR32(a,v) (*PA(volatile u32,(u32)(a))=(v))
#define RAMW8(o,v) (RAM8(o)=(v))
#define RAMW16(o,v) (RAM16(o)=(v))
#define RAMW32(o,v) (RAM32(o)=(v))
#endif
#ifdef ROMFINE
/* runtime lane memory: the program ROM data view is packed in 4 KB pieces (tools/build/rompack.py, one pointer per piece in ROMPG). Instructions that read ROM (the list LIFT_ROMSITES, from the byte census) use
   RDFn; every other access keeps the 64 KB page lookup, where PAGE[0..0x3f] is a zero page. ROM8/16/32 (constant ROM addresses) use the pieces too. */
extern u8 *ROMPG[1024];
#define ISROM(a) ((((u32)(a))&0x00c00000u)==0u)   /* a 68000 address has 24 bits: the upper byte of a register is ignored, as the page lookup does */
#if defined(ROMGUARD) || defined(ROMDEMAND)
/* lane demand (diagnosis) and lane permatch (demand loading): a read of a ROM granule (64 bytes) that the resident pack does not hold goes to mvc_romz(a). ROMGUARD: counted, the read goes on as before.
   ROMDEMAND: mvc_romz loads the 4 KB piece from the disc (Saturn) or the plain image (host) into a frame, sets sat_romc[piece] and ROMPG[piece]; the read then goes through the new pointer. A piece with
   sat_romc set is whole (every granule), so reads of it never leave the fast path again. */
extern void mvc_romz(u32 a); extern const u8 sat_romg[8192]; extern u8 sat_romc[1024];
extern u8 *mvc_rfx(u32 a,u32 n);   /* lane align (RUNTIME 69): the slow path of a read of a granule the core pack lacks (rt.c, tools/host/host_kernel.c): a frame of the cache, or the demand load of the piece; returns the pointer of the byte */
#ifdef MVC_RFP_EXT
/* lane mastercpu (RUNTIME 71): one shared function in the runtime (rt.c, the same rule with a bit table in place of the variable shifts) instead of a copy in every chunk */
extern u8 *mvc_rfp(u32 a,u32 n);
#else
static inline u8 *mvc_rfp(u32 a,u32 n){ u32 g=(a&0x3fffffu)>>6; if(!((sat_romg[g>>3]>>(g&7))&1)) return mvc_rfx(a,n); if((a&63u)+n>64u){ u32 h=g+1u; if(!((sat_romg[h>>3]>>(h&7))&1)) return mvc_rfx(a,n); } return ROMPG[(a>>12)&0x3ffu]+(a&0xfffu); }
#endif
#define RFPN(a,n) mvc_rfp((u32)(a),(n))
#define RFP(a) mvc_rfp((u32)(a),1u)
#else
#define RFP(a) (ROMPG[((u32)(a)>>12)&0x3ffu]+((u32)(a)&0xfffu))
#define RFPN(a,n) RFP(a)
#endif
#ifdef HOST
#ifdef BCEN
#define RFB(a,n) bcen((u32)(a),(n))
#else
#define RFB(a,n) ((void)0)
#endif
#define RDF8(a) (ISROM(a)?(RFB(a,1),(u8)*RFPN(a,1)):RD8(a))
#define RDF16(a) (ISROM(a)?(RFB(a,2),(u16)be16r(RFPN(a,2))):RD16(a))
#define RDF32(a) (ISROM(a)?(RFB(a,4),be32r(RFPN(a,4))):RD32(a))
#undef ROM8
#undef ROM16
#undef ROM32
#define ROM8(o) (RFB(o,1),(u8)*RFPN(o,1))
#define ROM16(o) (RFB(o,2),(u16)be16r(RFPN(o,2)))
#define ROM32(o) (RFB(o,4),be32r(RFPN(o,4)))
#else
#define RDF8(a) (ISROM(a)?*(volatile u8*)RFPN(a,1):RD8(a))
#define RDF16(a) (ISROM(a)?*(volatile u16*)RFPN(a,2):RD16(a))
/* lane hwmodel2: a 68000 long read at a word aligned address that is not long aligned (2 mod 4) is legal there; on an SH-2 a 32 bit read at such an address is an address error (Ymir reads the aligned word pair, Yaba composes it). ROM longs go through mvc_ld32 */
static inline u32 mvc_ld32(const u8 *p){ if(!((u32)p&3u)) return *(const volatile u32*)p; if(!((u32)p&1u)) return ((u32)*(const volatile u16*)p<<16)|*(const volatile u16*)(p+2); return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3]; }
#if defined(MVC_RESIDENT_LONG) && MVC_RESIDENT_LONG
#if !defined(ROMGRAN) || !defined(MVC_RFP_EXT) || !defined(ROMDEMAND)
#error "MVC_RESIDENT_LONG needs ROMGRAN, MVC_RFP_EXT and ROMDEMAND"
#endif
extern u32 mvc_cross_long(u32 a);
static inline u32 mvc_data_long(u32 a){
    if ((a & 63u) == 62u && ((a >> 6) & 63u) != 63u) return mvc_cross_long(a);
    return mvc_ld32(RFPN(a,4));
}
#define RDF32(a) (ISROM(a)?mvc_data_long((u32)(a)):RD32(a))
#else
#define RDF32(a) (ISROM(a)?mvc_ld32(RFPN(a,4)):RD32(a))
#endif
#undef ROM8
#undef ROM16
#undef ROM32
#define ROM8(o) (*(const u8*)RFPN(o,1))
#define ROM16(o) (*(const u16*)RFPN(o,2))
#define ROM32(o) mvc_ld32(RFPN(o,4))
#endif
#else
#define RDF8(a) RD8(a)
#define RDF16(a) RD16(a)
#define RDF32(a) RD32(a)
#endif
/* lane romclass (98): RDC = the RDF rule as a call (rt.c mvc_rdc8/16/32, cold code), for the read sites of code no census route ran (lifter env LIFT_ROMCOLD) */
#if defined(ROMFINE) && !defined(HOST)
extern u8 mvc_rdc8(u32 a); extern u16 mvc_rdc16(u32 a); extern u32 mvc_rdc32(u32 a);
#define RDC8(a) mvc_rdc8((u32)(a))
#define RDC16(a) mvc_rdc16((u32)(a))
#define RDC32(a) mvc_rdc32((u32)(a))
#else
#define RDC8(a) RDF8(a)
#define RDC16(a) RDF16(a)
#define RDC32(a) RDF32(a)
#endif
#ifdef FASTCHK
extern int mvc_fastviol(u32 a, int w);
#define FASTV(a) ((((u32)(a)>>16)&0xff)!=0xff&&mvc_fastviol((u32)(a),0))
#define FASTW(a) ((((u32)(a)>>16)&0xff)!=0xff&&mvc_fastviol((u32)(a),1))
#define RDR8(a) (FASTV(a)?RD8(a):RAM8((u32)(a)&0xffffu))
#define RDR16(a) (FASTV(a)?RD16(a):RAM16((u32)(a)&0xffffu))
#define RDR32(a) (FASTV(a)?RD32(a):RAM32((u32)(a)&0xffffu))
#define WRR8(a,v) do{if(FASTW(a))WR8(a,v);else RAMW8((u32)(a)&0xffffu,(v));}while(0)
#define WRR16(a,v) do{if(FASTW(a))WR16(a,v);else RAMW16((u32)(a)&0xffffu,(v));}while(0)
#define WRR32(a,v) do{if(FASTW(a))WR32(a,v);else RAMW32((u32)(a)&0xffffu,(v));}while(0)
#else
#define RDR8(a) RAM8((u32)(a)&0xffffu)
#define RDR16(a) RAM16((u32)(a)&0xffffu)
#define RDR32(a) RAM32((u32)(a)&0xffffu)
#define WRR8(a,v) RAMW8((u32)(a)&0xffffu,(v))
#define WRR16(a,v) RAMW16((u32)(a)&0xffffu,(v))
#define WRR32(a,v) RAMW32((u32)(a)&0xffffu,(v))
#endif
#ifdef SAT_BGDIRTY
/* lane bakebg: a store at a site of the list LIFT_BGD (tools/bakebg/bg_sites.py) marks the 128 byte granule of the stage map pages it hit (0x908000..0x91ffff), after the store: the slave's scroll cell compare
   (saturn/gfx/sat_bgcells.h) only looks at cells whose granule was marked */
extern volatile u8 sat_bgd[768];extern volatile u32 sat_bgd_any;
#define BGD_MARK(a) do{u32 o_=((u32)(a)&0xffffffu)-0x908000u;if(o_<0x18000u){sat_bgd[o_>>7]=1;sat_bgd_any=1;}}while(0)
#ifdef SAT_PALDIRTY
/* lane tick6 (RUNTIME 72): the sites of the list LIFT_PAL (tools/gfx/pal_sites.py) mark the 32 byte group of the CPS palette page (6 KB at the CPS-A word 5 base, sat_palbase_o) a store hits, BEFORE the store (lane palon: the hand-off copies a marked group twice): the master's
   hand-off copy of the palette then copies only the marked groups (sat_gfx.c snap_pal_dirty). WRP: a palette site, WRB: a site of both lists. A long store at the end of a group also marks the next group. */
extern volatile u8 sat_pald[256];extern u32 sat_palbase_o;
#define PALD_MARK(a) do{u32 p_=((u32)(a)&0xffffffu)-0x900000u-sat_palbase_o;if(p_<0x1800u)sat_pald[p_>>5]=1;}while(0)
#define PALD_MARK32(a) do{u32 p_=((u32)(a)&0xffffffu)-0x900000u-sat_palbase_o;if(p_<0x1800u){sat_pald[p_>>5]=1;sat_pald[(p_+3u)>>5]=1;}}while(0)
#define WRP8(a,v) do{u32 a_=(u32)(a);PALD_MARK(a_);WR8(a_,(v));}while(0)
#define WRP16(a,v) do{u32 a_=(u32)(a);PALD_MARK(a_);WR16(a_,(v));}while(0)
#define WRP32(a,v) do{u32 a_=(u32)(a);PALD_MARK32(a_);WR32(a_,(v));}while(0)
#define WRB8(a,v) do{u32 a_=(u32)(a);PALD_MARK(a_);WR8(a_,(v));BGD_MARK(a_);}while(0)
#define WRB16(a,v) do{u32 a_=(u32)(a);PALD_MARK(a_);WR16(a_,(v));BGD_MARK(a_);}while(0)
#define WRB32(a,v) do{u32 a_=(u32)(a);PALD_MARK32(a_);WR32(a_,(v));BGD_MARK(a_);}while(0)
/* lane palmark: the stores the static analysis proved cannot reach the palette page are checked at run time in a LIFT_PALCHK lift (host build): a store that does reach it is counted with its pc, a missed mark. */
extern void sat_palchk_miss(u32 pc,u32 a,u32 n);
#define PALCHK(pc,a,n) do{u32 p_=((u32)(a)&0xffffffu)-0x900000u-sat_palbase_o;if((p_<0x1800u||p_+(n)-1u<0x1800u)&&sat_palbase_o<0x40000u)sat_palchk_miss((pc),(a),(n));}while(0)
#define WRU8(pc,a,v) do{u32 a_=(u32)(a);WR8(a_,(v));PALCHK(pc,a_,1);}while(0)
#define WRU16(pc,a,v) do{u32 a_=(u32)(a);WR16(a_,(v));PALCHK(pc,a_,2);}while(0)
#define WRU32(pc,a,v) do{u32 a_=(u32)(a);WR32(a_,(v));PALCHK(pc,a_,4);}while(0)
/* lane palon: LIFT_PALCNT lift (host build): a marked site counts its executions and page hits per pc (host_kernel.c sat_pald_markc, env PALCNT=file) and marks as usual */
extern void sat_pald_markc(u32 pc,u32 a,u32 n);
#define WRQ8(pc,a,v) do{u32 a_=(u32)(a);WR8(a_,(v));sat_pald_markc((pc),a_,1u);}while(0)
#define WRQ16(pc,a,v) do{u32 a_=(u32)(a);WR16(a_,(v));sat_pald_markc((pc),a_,2u);}while(0)
#define WRQ32(pc,a,v) do{u32 a_=(u32)(a);WR32(a_,(v));sat_pald_markc((pc),a_,4u);}while(0)
#else
#define WRP8(a,v) WR8(a,v)
#define WRP16(a,v) WR16(a,v)
#define WRP32(a,v) WR32(a,v)
#define WRB8(a,v) do{u32 a_=(u32)(a);WR8(a_,(v));BGD_MARK(a_);}while(0)
#define WRB16(a,v) do{u32 a_=(u32)(a);WR16(a_,(v));BGD_MARK(a_);}while(0)
#define WRB32(a,v) do{u32 a_=(u32)(a);WR32(a_,(v));BGD_MARK(a_);}while(0)
#define WRU8(pc,a,v) WR8(a,v)
#define WRU16(pc,a,v) WR16(a,v)
#define WRU32(pc,a,v) WR32(a,v)
#endif
#define WRD8(a,v) do{u32 a_=(u32)(a);WR8(a_,(v));BGD_MARK(a_);}while(0)
#define WRD16(a,v) do{u32 a_=(u32)(a);WR16(a_,(v));BGD_MARK(a_);}while(0)
#define WRD32(a,v) do{u32 a_=(u32)(a);WR32(a_,(v));BGD_MARK(a_);}while(0)
#else
#define WRD8(a,v) WR8(a,v)
#define WRD16(a,v) WR16(a,v)
#define WRD32(a,v) WR32(a,v)
#define WRU8(pc,a,v) WR8(a,v)
#define WRU16(pc,a,v) WR16(a,v)
#define WRU32(pc,a,v) WR32(a,v)
#define WRP8(a,v) WR8(a,v)
#define WRP16(a,v) WR16(a,v)
#define WRP32(a,v) WR32(a,v)
#define WRB8(a,v) WR8(a,v)
#define WRB16(a,v) WR16(a,v)
#define WRB32(a,v) WR32(a,v)
#endif
#define SHL8(o,n) ((n)>=8?0:(u8)((o)<<(n)))
#define SHL16(o,n) ((n)>=16?0:(u16)((o)<<(n)))
#define SHL32(o,n) ((n)>=32?0:((o)<<(n)))
#define SHR8(o,n) ((n)>=8?0:(u8)((o)>>(n)))
#define SHR16(o,n) ((n)>=16?0:(u16)((o)>>(n)))
#define SHR32(o,n) ((n)>=32?0:((o)>>(n)))
#define ASR8(o,n) ((u8)((s8)(o)>>((n)>7?7:(n))))
#define ASR16(o,n) ((u16)((s16)(o)>>((n)>15?15:(n))))
#define ASR32(o,n) ((u32)((s32)(o)>>((n)>31?31:(n))))
#define ROL8(o,n) ((u8)(((o)<<((n)&7))|((o)>>((8-(n))&7))))
#define ROL16(o,n) ((u16)(((o)<<((n)&15))|((o)>>((16-(n))&15))))
#define ROL32(o,n) (((o)<<((n)&31))|((o)>>((32-(n))&31)))
#define ROR8(o,n) ROL8(o,(8-(n))&7)
#define ROR16(o,n) ROL16(o,(16-(n))&15)
#define ROR32(o,n) ROL32(o,(32-(n))&31)
extern u32 f_roxl(u32,int,int,int*);
#define ROXL8(o,n) ((u8)f_roxl(o,n,8,&fx))
#define ROXL16(o,n) ((u16)f_roxl(o,n,16,&fx))
#define ROXL32(o,n) f_roxl(o,n,32,&fx)
#define ROXR8(o,n) ((u8)f_roxl(o,n,-8,&fx))
#define ROXR16(o,n) ((u16)f_roxl(o,n,-16,&fx))
#define ROXR32(o,n) f_roxl(o,n,-32,&fx)
extern u32 f_abcd(u32,u32,int*,int*,int*),f_sbcd(u32,u32,int*,int*,int*),f_nbcd(u32,int*,int*,int*);extern u32 f_divu(u32,u32,int*),f_divs(u32,u32,int*);extern void f_dispatch(u32),f_badjump(u32),f_sysreg(void),f_unhandled(u32),f_setsr(u32);
#define DIVU(a,b) f_divu(a,b)
#define DIVS(a,b) f_divs(a,b)
#define BADJUMP(a) f_badjump(a)
#ifdef DISPATCH_LOG
extern void f_dispatch_site(u32,u32);
#define DISPATCH(s,a) f_dispatch_site(s,a)
#else
#define DISPATCH(s,a) f_dispatch(a)
#endif
extern u32 IOR8(u32),IOR16(u32),IOR32(u32);extern void IOW8(u32,u32),IOW16(u32,u32),IOW32(u32,u32);
#ifdef LIFT_TEST
#define RTE() f_sysreg()
#else
#define RTE() return
#endif
#define SYSREG() f_sysreg()
#define UNHANDLED(a) f_unhandled(a)
#define CCOUT() (R->ccz=fz,R->ccn=fn,R->ccc=fc,R->ccv=fv,R->ccx=fx)
#define CCAFTER() (fz=R->ccz,fn=R->ccn,fc=R->ccc,fv=R->ccv,fx=R->ccx)
#define CARRYA(o,s,v,x) ((u32)(v)<(u32)(o)||(x&&(u32)(v)==(u32)(o)))
#define CARRYS(o,s,v,x) ((u32)(o)<(u32)(s)||(x&&(u32)(o)==(u32)(s)))
"""


ISLAND_PRE = r"""#include "mvc_objlist.h"
#if defined(HOST)&&defined(PREEMPT)
extern int isl_off;
#define ISL_OK(lo,hi) (!isl_off&&(irq_pc<(lo)||irq_pc>=(hi)))   /* a golden interrupt pending inside the loop's pc range must land inside it: run the lifted loop */
#else
#define ISL_OK(lo,hi) 1
#endif
#if defined(HOST)&&defined(PREEMPT)
#define ISL_NOTE(site,n) isl_note(site,n)
#else
#define ISL_NOTE(site,n)
#endif
#include "mvc_fill.h"
#include "mvc_sprite.h"
#include "mvc_gfxloops.h"
#define ISL_FLAGS(ar,lm) (fz=((ar)==(lm)),fn=((s32)((ar)-(lm))<0),fc=((u32)(ar)<(u32)(lm)),fv=((((s32)(ar)<0)!=((s32)(lm)<0))&&(((s32)((ar)-(lm))<0)!=((s32)(ar)<0))))
#ifdef ISL_CHECK   /* host differential: run the native copy on the real state, restore, let the lifted loop run, compare at the loop exit (isl_begin, isl_verify: host_kernel.c) */
extern int isl_begin(u32 site,u32 src,u32 dst,u32 n);extern void isl_verify(u32 site);extern void isl_note(u32 site,u32 n);
#define ISL_OBJCOPY(site,src,lo,hi,endlab,...) do{if(ISL_OK(lo,hi))isl_begin(site,src,a4,((u32)(u16)d0)+1u);}while(0)
#define ISL_VERIFY(site) isl_verify(site)
extern int isl_fbegin(u32 site,u32 a0,u32 v0,u32 v1,u32 lim);extern void isl_fverify(u32 site,u32 a0);
#define ISL_FILL2(site,ar,r0,r1,lm,lo,hi,endlab,...) do{if(ISL_OK(lo,hi))isl_fbegin(site,ar,r0,r1,lm);}while(0)
#define ISL_FVERIFY(site,ar) isl_fverify(site,ar)
extern int isl_garmed(void);extern void isl_gpre(u32 site);extern void isl_gpost(u32 site,const int*fl);extern void isl_gnot(u32 site);extern void isl_gverify(u32 site,u32 mask,int fz,int fn,int fc,int fv,int fx);
#define ISL_GL(site,lo,hi,endlab,call,...) do{if(ISL_OK(lo,hi)&&!isl_garmed()){int fl_[5];fl_[4]=-1;isl_gpre(site);if(call)isl_gpost(site,fl_);else isl_gnot(site);}}while(0)
#define ISL_GVERIFY(site,mask) isl_gverify(site,mask,fz,fn,fc,fv,fx)
extern int isl_sbegin(u32 site,u32 a1,u32 a2,u32 a4,u32 d4,u32 d1,u32 d6,u32 n);extern void isl_sverify(u32 site,u32 fz,u32 fn,u32 fc,u32 fv);
#define ISL_SPRITE(site,lo,hi,endlab,...) do{if(ISL_OK(lo,hi)&&(u16)d7>=3u)isl_sbegin(site,a1,a2,a4,d4,d1,d6,((u32)(u16)d7)+1u);}while(0)
#define ISL_SVERIFY(site) isl_sverify(site,fz,fn,fc,fv)
#else
#ifdef LIFT_PACE
#define ISL_PCK() PACEC(0)
#define ISL_PC_OBJ(n,nz,o1,a4_,F,A,B,Z) PACEXI((F)+(n)*(A)+(nz)*(B)+((n)-(nz))*(u32)(s32)(Z))
#define ISL_PC_SPR(n,F,A) PACEXI((F)+(n)*(A))
#define ISL_PC_FIL(n,A,Z) PACEXI((n)*(A)+((n)-1u)*(u32)(s32)(Z))
#define ISL_PC_GL(cost) PACEXI(cost)
#else
#define ISL_PCK()
#define ISL_PC_OBJ(...)
#define ISL_PC_SPR(...)
#define ISL_PC_FIL(...)
#define ISL_PC_GL(...)
#endif
#define ISL_OBJCOPY(site,src,lo,hi,endlab,...) do{if(ISL_OK(lo,hi)){u32 o_[4];if(mvc_isl_objcopy(PAGE,(src),a4,((u32)(u16)d0)+1u,o_)){ISL_NOTE(site,((u32)(u16)d0)+1u);ISL_PC_OBJ(((u32)(u16)d0)+1u,(o_[1]-a4)>>3,0,0,__VA_ARGS__);ISL_PCK();a0=o_[0];a4=o_[1];d1=o_[2];d2=o_[3];d0|=0xffffu;goto endlab;}}}while(0)
#define ISL_VERIFY(site)
#define ISL_SVERIFY(site)
#define ISL_SPRITE(site,lo,hi,endlab,...) do{if(ISL_OK(lo,hi)&&(u16)d7>=3u){u32 o_[6];if(mvc_isl_sprite(PAGE,a1,a2,a4,d4,d1,d6,((u32)(u16)d7)+1u,o_)){ISL_NOTE(site,((u32)(u16)d7)+1u);ISL_PC_SPR(((u32)(u16)d7)+1u,__VA_ARGS__);ISL_PCK();a1=o_[0];a2=o_[1];a4=o_[2];d4=o_[3];d2=o_[4];d0=(d0&0xffff0000u)|o_[5];d7|=0xffffu;fz=(d4==0);fn=((s32)d4<0);fc=0;fv=0;goto endlab;}}}while(0)
#define ISL_FVERIFY(site,ar)
#define ISL_GL(site,lo,hi,endlab,call,pre,cost) do{if(ISL_OK(lo,hi)){int fl_[5];u32 pn_=(pre);fl_[4]=-1;if(call){ISL_NOTE(site,1);ISL_PC_GL(cost);ISL_PCK();fz=fl_[0];fn=fl_[1];fc=fl_[2];fv=fl_[3];if(fl_[4]>=0)fx=fl_[4];goto endlab;}}}while(0)
#define ISL_GVERIFY(site,mask)
#define ISL_FILL2(site,ar,r0,r1,lm,lo,hi,endlab,...) do{if(ISL_OK(lo,hi)){u32 o_[1];if(mvc_isl_fill2(PAGE,ar,r0,r1,lm,o_)){ISL_NOTE(site,(o_[0]-(ar))>>2);ISL_PC_FIL((o_[0]-(ar))>>2,__VA_ARGS__);ISL_PCK();ar=o_[0];ISL_FLAGS(ar,lm);goto endlab;}}}while(0)
#endif
"""


ROMSITES = set()      # LIFT_ROMSITES=file: 68000 instruction addresses (hex, one a line) that read the program ROM in the byte census; their generic reads use the 4 KB piece table (RDFn, ROMFINE)
if _os.environ.get("LIFT_ROMSITES"):
    ROMSITES = {int(l, 16) for l in open(_os.environ["LIFT_ROMSITES"]) if l.strip()}
ROMCOLD = set()       # LIFT_ROMCOLD=file: 68000 instruction addresses (hex, one a line) whose plain reads get the out of line ROM aware read (RDC); sites of ROMSITES keep the inline RDF
if _os.environ.get("LIFT_ROMCOLD"):
    ROMCOLD = {int(l, 16) for l in open(_os.environ["LIFT_ROMCOLD"]) if l.strip()}
FAST = [r for r in _os.environ.get("LIFT_FAST", "").split(",") if r]      # base registers whose accesses go straight to work RAM (runtime lane 4): "a6,a7"
FAST_RX = None
if FAST:
    _alt = "|".join(r"\(%s\+\(-?\d+\)\)|%s" % (r, r) for r in FAST)
    FAST_RX = re.compile(r"(?<![A-Za-z_])(RD|WR)(8|16|32)\((" + _alt + r")(?=[,)])")
FAST_STATS = collections.Counter()


BGD_SITES = set()      # LIFT_BGD=file: 68000 instruction addresses (hex, one a line, # comments) whose generic stores (WR8/16/32) mark the stage map granule they hit (lane bakebg, SAT_BGDIRTY)
if _os.environ.get("LIFT_BGD"):
    BGD_SITES = {int(l.split("#")[0].strip(), 16) for l in open(_os.environ["LIFT_BGD"]) if l.split("#")[0].strip()}
BGD_CALL = set()       # LIFT_BGDCALL=file: more map sites whose mark is a call after the store (saturn/rt/bgdmark.S, sat_bgd_m1 / sat_bgd_m4) in place of the inline mark of LIFT_BGD: about 10 bytes a site against 40 to 60
if _os.environ.get("LIFT_BGDCALL"):
    BGD_CALL = {int(l.split("#")[0].strip(), 16) for l in open(_os.environ["LIFT_BGDCALL"]) if l.split("#")[0].strip()}
BGD_CALL_HDR = """#if defined(SAT_BGDIRTY)&&!defined(HOST)
/* LIFT_BGDCALL: the map mark as a call, after the store. WRL: a map site, WRM: a map and palette site (the palette mark stays before the store). A long store marks the granule of both its words. */
extern void sat_bgd_m1(u32 a);extern void sat_bgd_m4(u32 a);
#define WRL8(a,v) do{u32 m_=(u32)(a);WR8(m_,(v));sat_bgd_m1(m_);}while(0)
#define WRL16(a,v) do{u32 m_=(u32)(a);WR16(m_,(v));sat_bgd_m1(m_);}while(0)
#define WRL32(a,v) do{u32 m_=(u32)(a);WR32(m_,(v));sat_bgd_m4(m_);}while(0)
#define WRM8(a,v) do{u32 m_=(u32)(a);WRP8(m_,(v));sat_bgd_m1(m_);}while(0)
#define WRM16(a,v) do{u32 m_=(u32)(a);WRP16(m_,(v));sat_bgd_m1(m_);}while(0)
#define WRM32(a,v) do{u32 m_=(u32)(a);WRP32(m_,(v));sat_bgd_m4(m_);}while(0)
#else
#define WRL8(a,v) WRD8(a,v)
#define WRL16(a,v) WRD16(a,v)
#define WRL32(a,v) WRD32(a,v)
#define WRM8(a,v) WRB8(a,v)
#define WRM16(a,v) WRB16(a,v)
#define WRM32(a,v) WRB32(a,v)
#endif
"""
PAL_SITES = set()      # LIFT_PAL=file: 68000 instruction addresses whose generic stores mark the CPS palette page group they hit (lane tick6, SAT_PALDIRTY); a site in both lists marks both
if _os.environ.get("LIFT_PAL"):
    PAL_SITES = {int(l.split("#")[0].strip(), 16) for l in open(_os.environ["LIFT_PAL"]) if l.split("#")[0].strip()}
BGD_RX = re.compile(r"(?<![A-Za-z_])WR(8|16|32)\(")
BGD_STATS = collections.Counter()


PALSPAN_ON = _os.environ.get("LIFT_PALSPAN") == "1"      # lane palon: a movem of several stores (consecutive, ascending) marks once for its whole run (sat_pald_markn), not once a store (needs LIFT_PALCALL)
PAL_HOT = set()      # LIFT_PALHOT=file: marked sites that run often (route census, performance only: the list never decides which stores are marked): the mark is guarded by a test of the page number, so a store outside 0x8f0000..0x92ffff costs no call (needs LIFT_PALCALL)
if _os.environ.get("LIFT_PALHOT"):
    PAL_HOT = {int(l.split("#")[0].strip(), 16) for l in open(_os.environ["LIFT_PALHOT"]) if l.split("#")[0].strip()}
PALCALL_ON = _os.environ.get("LIFT_PALCALL") == "1"
RX_SPAN = re.compile(r"^" + re.escape("{{u32 p=") + r"([^;]+);((?:WR(?:8|16|32)" + re.escape("(p,") + r"[^;]*" + re.escape(");p+=") + r"\d+;){2,})" + re.escape("}}") + r"\s*$")
RX_SPAN_ST = re.compile(r"p\+=(\d+);")
PALCNT_ON = _os.environ.get("LIFT_PALCNT") == "1"      # lane palon: host build that counts the executions of every marked site (WRQn)
PALCHK_ON = _os.environ.get("LIFT_PALCHK") == "1"      # lane palmark: every generic store at a site that is not marked checks at run time that it misses the palette page (host build, WRUn)


def bgdify(t):
    """Stores of the listed instructions become WRDn (map site: store, then mark), WRPn (palette site) or WRBn (both): the text of an instruction runs from its P(0x..u); marker to the next one.
    With LIFT_PALCHK the stores of the other sites become WRUn(pc, ..): the run time check of the static analysis."""
    if not BGD_SITES and not PAL_SITES and not PALCHK_ON and not BGD_CALL:
        return t
    parts = re.split(r"(P\(0x[0-9a-f]+u\);)", t)
    for i in range(1, len(parts) - 1, 2):
        pc = int(parts[i][4:-3], 16)
        b, q = pc in BGD_SITES, pc in PAL_SITES
        if pc in BGD_CALL:
            if b or pc in PAL_HOT or PALCNT_ON or PALCHK_ON or RX_SPAN.match(parts[i + 1]):
                raise SystemExit(f"LIFT_BGDCALL: site {pc:x} is in LIFT_BGD or LIFT_PALHOT, is a movem run, or this is a count or check lift: not supported")
            parts[i + 1], n = BGD_RX.subn(lambda m: "WR" + ("M" if q else "L") + m[1] + "(", parts[i + 1])
            if not n:
                raise SystemExit(f"LIFT_BGDCALL: no generic store at {pc:x}")
            BGD_STATS["call_sites"] += 1
            continue
        if q and not b and PALCALL_ON and not PALCNT_ON and (PALSPAN_ON or pc in PAL_HOT):
            t0 = parts[i + 1]
            ms = RX_SPAN.match(t0) if PALSPAN_ON else None
            if ms:      # one mark for the whole run of a movem: the stores stay plain, the run is marked after them
                tot = sum(int(x) for x in RX_SPAN_ST.findall(ms[2]))
                body = "{{u32 p=" + ms[1] + ",p0_=p;" + ("if(PALD_RNG(p0_," + str(tot) + "u))" if pc in PAL_HOT else "") + "PALD_TN(p0_," + str(tot) + "u);" + ms[2] + "}}"
                parts[i + 1], n = body, 1
                BGD_STATS["span_sites"] += 1
            else:
                tag = "H" if pc in PAL_HOT else "P"
                parts[i + 1], n = BGD_RX.subn(lambda m: "WR" + tag + m[1] + "(", t0)
            BGD_STATS["sites"] += 1 if n else 0
            BGD_STATS["stores"] += n
            BGD_STATS["pal_sites"] += 1 if n else 0
        elif q and not b and PALCNT_ON:
            parts[i + 1], n = BGD_RX.subn(lambda m: "WRQ" + m[1] + "(0x%x," % pc, parts[i + 1])
            BGD_STATS["sites"] += 1 if n else 0
            BGD_STATS["stores"] += n
        elif b or q:
            tag = ("G" if PALCALL_ON and not PALCNT_ON else "B") if b and q else "D" if b else "P"      # G (lane palon): a site of both lists, the palette mark behind the exact range test (they all run every frame: the stage map writers)
            parts[i + 1], n = BGD_RX.subn(lambda m: "WR" + tag + m[1] + "(", parts[i + 1])
            BGD_STATS["sites"] += 1 if n else 0
            BGD_STATS["stores"] += n
            if q: BGD_STATS["pal_sites"] += 1 if n else 0
        elif PALCHK_ON:
            parts[i + 1], n = BGD_RX.subn(lambda m: "WRU" + m[1] + "(0x%x," % pc, parts[i + 1])
            BGD_STATS["chk_stores"] += n
    return "".join(parts)


def fastify(t):
    """Accesses whose address is a FAST register (alone or plus a constant) skip the page lookup: RDRn / WRRn (work RAM at address & 0xffff). The host runner can check the premise (-DFASTCHK)."""
    if FAST_RX is None:
        return t

    def f(m):
        FAST_STATS[m[1] + m[2]] += 1
        return f"{m[1]}R{m[2]}({m[3]}"
    return FAST_RX.sub(f, t)


def render(fn, code, mode):
    regs = sorted(fn.regs)
    head = f"void f_{fn.entry:x}(void){{int fz=0,fn=0,fc=0,fv=0,fx=0;"
    defs = []
    if mode == "local":
        head += "".join(f"u32 {r}=R->{r[0]}[{r[1]}];" for r in regs)
        wb = "".join(f"R->{r[0]}[{r[1]}]={r};" for r in regs)
        rl = "".join(f"{r}=R->{r[0]}[{r[1]}];" for r in regs)
        text = []
        for c in code:
            c = re.sub(r"(f_[0-9a-z]+\(\);|f_dispatch\([^;]*\);|DISPATCH\([^;]*\);)", lambda m: wb + m[1] + rl, c)
            c = c.replace("return;", wb + "return;")
            text.append(c)
        code = text
    else:
        if REGLOC and mode == "mem" and (REGLOC_LIST is None or fn.entry in REGLOC_LIST):
            if SUMS is None:
                raise SystemExit("LIFT_REGLOC=1 needs LIFT_SUMS=<call summaries json> (python tools/code/lift68k.py sums OUT.json)")
            tx = sorted(set(regs) | set(liftopt._REGTOK.findall(" ".join(code))))
            res = liftopt.convert(fn.entry, code, tx, SUMS, REGLOC_STAT, REGLOC_N)
            if res is None:
                REGLOC_STAT["skipped"] += 1
            else:
                REGLOC_STAT["converted"] += 1
                code, decl, tailwb, locs = res
                head += decl
                code = code + [tailwb]
                regs = [r for r in tx if r not in locs]
        for r in regs:
            defs.append(f"#define {r} (R->{r[0]}[{r[1]}])")
    und = [f"#undef {r}" for r in regs] if mode != "local" else []
    return "\n".join(defs + [head] + code + ["}"] + und) + "\n"


def main():
    if _argv[1] == "splitmap":      # compute the shared-tail entries once: lift68k.py splitmap
        FUNCS.clear()
        FUNCS.update(BASE_FUNCS)
        add = split_shared(BASE_FUNCS)
        json.dump(sorted(add), open(_SPLIT, "w"))
        fi = compute_flagin(FUNCS)
        json.dump(fi, open(_FLAGIN, "w"))
        FUNCS_FLAG = fi
        print("functions with flags live at entry", len(fi))
        print("shared-tail entries added", len(add), "functions now", len(FUNCS))
        return
    if _argv[1] == "sums":      # lane liftopt: lift68k.py sums OUT.json: the register read and write summaries (transitive over the calls) of every lifted function, for LIFT_SUMS
        if REGLOC:
            raise SystemExit("sums: run without LIFT_REGLOC")
        ccret = cc_return_set()
        base = {}
        for a in sorted(FUNCS - NATIVE):
            try:
                fn, code = lift(a, ccret, "mem")
            except Exception as ex:
                print("sums: skipped", hex(a), ex)
                continue
            base[a] = liftopt.basic_sums(code)
        sm = liftopt.closure(base, set(base))
        pathlib.Path(_argv[2]).write_text(json.dumps({f"{a:x}": list(v) for a, v in sm.items()}))
        print("sums:", len(sm), "functions;", sum(1 for v in sm.values() if v[1] == liftopt.LOCAL), "write everything;", sum(1 for v in sm.values() if v[0] == liftopt.LOCAL), "read everything")
        return
    out = pathlib.Path(_argv[1])
    mode = _argv[2]
    addrs = _argv[3:]
    if addrs and addrs[0].startswith("@"):
        addrs = pathlib.Path(addrs[0][1:]).read_text().split()
    addrs = [int(a, 16) for a in addrs if int(a, 16) not in NATIVE] or sorted(FUNCS - NATIVE)
    out.mkdir(parents=True, exist_ok=True)
    ccret = cc_return_set()
    calls, traps = set(), set()
    text = []
    for a in addrs:
        fn, code = lift(a, ccret, mode)
        t = bgdify(fastify(render(fn, code, mode)))
        # A 68000 branch to an odd address is an address error, never a function: such targets come from data decoded as code.
        t = re.sub(r"(?<![0-9a-zA-Z_])f_([0-9a-f]*[13579bdf])[(][)];", lambda m: f"UNHANDLED(0x{m[1]});", t)
        calls |= set(re.findall(r"\bf_([0-9a-f]+)\(\)", t))
        traps |= set(re.findall(r"\bf_(trap\d+)\(0x", t))
        text.append(t)
    decl = "".join(f"extern void f_{c}(void);\n" for c in sorted(calls)) + "".join(f"extern void f_{c}(u32);\n" for c in sorted(traps))
    hdr = ("#define SAT_PACE_SLACK 1\n" if _os.environ.get("LIFT_PACE_SLACK") == "1" else "") + HEADER      # lane pacing2: the pacing clock as one register of slack (used minus grant), saturn/rt/rt.c SAT_PACE_SLACK
    if _os.environ.get("LIFT_PALCALL") == "1":      # lane palmark: the palette mark is a call (rt.c sat_pald_m1, sat_pald_m4, sat_pald_markn: lane palon) in place of the inline compare, store and set
        hdr = hdr.replace("#define PALD_MARK(a) do{u32 p_=((u32)(a)&0xffffffu)-0x900000u-sat_palbase_o;if(p_<0x1800u)sat_pald[p_>>5]=1;}while(0)",
                          "extern void sat_pald_m1(u32 a);extern void sat_pald_m4(u32 a);extern void sat_pald_markn(u32 a,u32 n);\n"
                          "/* lane palfit: -DSAT_PALTRAP (the Saturn build, build.py --pal-trap 1) makes every mark a 2 byte trap instruction (saturn/rt/sat_paltrap.h); without it (the host runner) a call of the same C function */\n"
                          "#ifdef SAT_PALTRAP\n#include \"sat_paltrap.h\"\n#else\n#define PALD_T1(a) sat_pald_m1((u32)(a))\n#define PALD_T4(a) sat_pald_m4((u32)(a))\n#define PALD_TN(a,n) sat_pald_markn((u32)(a),(u32)(n))\n#endif\n#define PALD_MARK(a) PALD_T1(a)\n"
                          "extern u32 sat_pal_lo;\n#define PALD_RNG(a,n) ((((u32)(a)&0xffffffu)-sat_pal_lo+((n)-1u))<(0x1800u+((n)-1u)))\n"
                          "#define WRH8(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,1u))PALD_T1(a_);WR8(a_,(v));}while(0)\n"
                          "#define WRH16(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,1u))PALD_T1(a_);WR16(a_,(v));}while(0)\n"
                          "#define WRH32(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,4u))PALD_T4(a_);WR32(a_,(v));}while(0)\n"
                          "#define WRG8(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,1u))PALD_T1(a_);WR8(a_,(v));BGD_MARK(a_);}while(0)\n"
                          "#define WRG16(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,1u))PALD_T1(a_);WR16(a_,(v));BGD_MARK(a_);}while(0)\n"
                          "#define WRG32(a,v) do{u32 a_=(u32)(a);if(PALD_RNG(a_,4u))PALD_T4(a_);WR32(a_,(v));BGD_MARK(a_);}while(0)")
        hdr = hdr.replace("#define PALD_MARK32(a) do{u32 p_=((u32)(a)&0xffffffu)-0x900000u-sat_palbase_o;if(p_<0x1800u){sat_pald[p_>>5]=1;sat_pald[(p_+3u)>>5]=1;}}while(0)",
                          "#define PALD_MARK32(a) PALD_T4(a)")
    for kv in (_os.environ.get("LIFT_PACE_EXP", "") or "").split(","):     # size experiments (lane pacing2): nocheck = PACEC without the clock test, nox = no PACEX, nop = no PACE
        if kv == "nocheck":
            hdr = hdr.replace("#define PACEC(n) do{if((s32)(sat_pace_used-sat_pace_grant)>=0)sat_pace_hold();sat_pace_used+=(n);}while(0)", "#define PACEC(n) (sat_pace_used+=(n))")
        elif kv == "nox":
            hdr = hdr.replace("#define PACEX(n) (sat_pace_used+=(u32)(s32)(n))", "#define PACEX(n)")
        elif kv == "nop":
            hdr = hdr.replace("#define PACE(n) (sat_pace_used+=(n))", "#define PACE(n)")
    if BGD_CALL and any("WRL" in t or "WRM" in t for t in text):
        hdr += BGD_CALL_HDR
    _txt = ("#define LIFT_PACE 1\n" if PACE_BASE else "") + hdr + (ISLAND_PRE if ISLANDS else "") + decl + "".join(text)
    if not REGLOC:      # lane place (107): the PWB hook macro exists only with LIFT_REGLOC, so a lift with the switches off is byte identical to main's
        _txt = re.sub(r"#define PWB\(a,wb\)[^\n]*\n", "", _txt)
    (out / f"lifted_{mode}.c").write_text(_txt)
    stats.update({"island_" + k: v for k, v in ISLAND_STATS.items()})
    stats.update({"bgd_" + k: v for k, v in BGD_STATS.items()})
    stats["functions"] = len(addrs)
    stats.update({"regloc_" + k: v for k, v in REGLOC_STAT.items()})
    stats["romtaint_sites"] = TAINT_STATS["sites"]
    stats["romcold_sites"] = TAINT_STATS["cold"]
    stats["romtaint_functions"] = sum(1 for k in TAINT_STATS if k.startswith("fn:"))
    (out / f"romtaint_{mode}.txt").write_text("".join(k[3:] + " " + str(v) + chr(10) for k, v in sorted(TAINT_STATS.items()) if k.startswith("fn:")))
    stats["cc_return_funcs"] = len(ccret)
    (out / f"aborts_{mode}.txt").write_text(" ".join(f"{a:x}" for a in sorted(ABORTS)))
    json.dump(dict(stats=stats, unhandled=unh.most_common()), open(out / f"stats_{mode}.json", "w"), indent=0)
    print(dict(stats), unh.most_common(15))


if __name__ == "__main__":
    main()
