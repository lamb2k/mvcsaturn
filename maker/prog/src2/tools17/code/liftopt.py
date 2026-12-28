#!/usr/bin/env python
"""Lifter passes of lane liftopt (docs/notes/lanes/106-liftopt.md): the 68000 registers of a hot function in C locals instead of the Cpu struct behind r14.

Pass (a), LIFT_REGLOC=1 with LIFT_REGLOC_LIST=<file of hex function addresses> (hot list; game derived, outside git; unset = every function) and
LIFT_SUMS=<json> (made by `lift68k.py sums OUT.json`, the call summaries). A converted function
  - declares a local for every 68000 register it names except a7 (a7 stays in the struct: the interrupt handler of the runtime builds its frame from cpu.a[7],
    and the runtime's forced game interrupt saves and restores the whole struct around f_54a, see docs/notes/lanes/106-liftopt.md "Who reads the registers");
  - loads them from the struct at entry (the compiler drops the loads nobody reads);
  - writes back, before each call, the registers that may be modified since the last write back and that the callee (transitively) may read (the call summary);
    before a tail call, a computed jump (DISPATCH), a trap, and before every return, all of the possibly modified ones;
  - reloads after each call the registers the callee may write (the summary), after an unknown callee all of them.
The flow is the lifted text itself: one node a lifted instruction, successors the next node and every label the text names, a forward may-dirty analysis to a fixed
point. A function that names R->d or R->a (the native gfx island ISL_GL) is not converted. Everything here is text in, text out: no change of the 68000 semantics.
"""
import json
import re

REGS = [f"d{i}" for i in range(8)] + [f"a{i}" for i in range(8)]
BIT = {r: 1 << i for i, r in enumerate(REGS)}
A7 = BIT["a7"]
ALLM = (1 << 16) - 1
LOCAL = ALLM & ~A7          # the registers that may live in locals

_EVT = re.compile(
    r"(?P<call>\bf_(?P<addr>[0-9a-f]+)\(\);)"
    r"|(?P<trap>\bf_trap\d+\()"
    r"|(?P<disp>\bDISPATCH\()"
    r"|(?P<fatal>\b(?:BADJUMP|UNHANDLED)\()"
    r"|(?P<ret>\breturn;|\bRTE\(\);)"
    r"|(?P<isl>\bISL_(?P<islk>OBJCOPY|SPRITE|FILL2|GL)\()"
    r"|(?P<rarr>\bR->(?:d|a)\b)"
    r"|(?P<asg>(?<![A-Za-z_0-9>.])(?P<reg>[da][0-7])(?![A-Za-z_0-9])\s*(?:[-+*|&^]|<<|>>)?=(?!=))")
_REGTOK = re.compile(r"(?<![A-Za-z_0-9>.])([da][0-7])(?![A-Za-z_0-9])")
_LABDEF = re.compile(r"\bL([0-9a-f]+):;")
_LABREF = re.compile(r"\bL([0-9a-f]+)\b(?!:;)")
_COMPLEX = re.compile(r"\bif\(|\belse\b|\bswitch\(|\?|\bwhile\(|\bfor\(|\bdo\{|\bgoto\b|\bcase\b")
_TAIL = re.compile(r"\s*(?:CCAFTER\(\);\s*)?(?:return;|RTE\(\);)")
_FILL2 = re.compile(r"0x[0-9a-f]+u,([da][0-7]),")
# registers the island macros of the lifter header write (names, as in HEADER: ISL_OBJCOPY, ISL_SPRITE) ; ISL_FILL2 writes its second argument
ISL_W = {"OBJCOPY": ("a0", "a4", "d1", "d2", "d0"), "SPRITE": ("a1", "a2", "a4", "d4", "d2", "d0", "d7")}


def mask_of(names):
    m = 0
    for n in names:
        m |= BIT[n]
    return m


def names_of(m):
    return [r for r in REGS if m & BIT[r]]


def _skip_parens(t, i):
    """index just after the ')' that closes the '(' before position i (t[i-1] == '('), and after a following ';' if there is one"""
    d = 1
    while i < len(t) and d:
        c = t[i]
        if c == "(":
            d += 1
        elif c == ")":
            d -= 1
        i += 1
    if i < len(t) and t[i] == ";":
        i += 1
    return i


def scan(text):
    """events of one lifted instruction in text order: (kind, start, end, data)"""
    ev, pos = [], 0
    for m in _EVT.finditer(text):
        if m.start() < pos:
            continue
        if m.group("call"):
            ev.append(("call", m.start(), m.end(), int(m.group("addr"), 16)))
        elif m.group("trap"):
            e = _skip_parens(text, m.end())
            ev.append(("unk", m.start(), e, None)); pos = e
        elif m.group("disp"):
            e = _skip_parens(text, m.end())
            ev.append(("unk", m.start(), e, None)); pos = e
        elif m.group("fatal"):
            e = _skip_parens(text, m.end())
            ev.append(("fatal", m.start(), e, None)); pos = e
        elif m.group("ret"):
            ev.append(("ret", m.start(), m.end(), None))
        elif m.group("isl"):
            k = m.group("islk")
            if k == "GL":
                ev.append(("rarr", m.start(), m.end(), None))
            elif k == "FILL2":
                f = _FILL2.match(text, m.end())
                w = BIT[f.group(1)] if f else LOCAL
                ev.append(("asg", m.start(), m.end(), w & LOCAL))
            else:
                ev.append(("asg", m.start(), m.end(), mask_of(ISL_W[k]) & LOCAL))
        elif m.group("rarr"):
            ev.append(("rarr", m.start(), m.end(), None))
        else:
            ev.append(("asg", m.start(), m.end(), BIT[m.group("reg")] & LOCAL))
    return ev


def refs_of(text):
    return mask_of(set(_REGTOK.findall(text)))


def basic_sums(texts):
    """(refs, writes, calls, unknown) of one function's lifted text (mem form): the registers it names, the ones it may assign, the f_xxx addresses it calls, whether it holds a
    call of unknown effect (DISPATCH, a trap) or the native island ISL_GL (registers through R->)"""
    refs = w = 0
    calls, unk = set(), False
    for t in texts:
        refs |= refs_of(t)
        for kind, s, e, d in scan(t):
            if kind == "asg":
                w |= d
            elif kind == "call":
                calls.add(d)
            elif kind in ("unk", "rarr"):
                unk = True
    return refs & LOCAL, w, calls, unk


def closure(base, known):
    """transitive read and write masks. base: {addr: (refs, writes, calls, unknown)}; known: addresses whose summary exists. A call of an address without a summary is unknown (ALL)."""
    R = {a: (ALLM if b[3] else b[0]) for a, b in base.items()}
    W = {a: (ALLM if b[3] else b[1]) for a, b in base.items()}
    changed = True
    while changed:
        changed = False
        for a, b in base.items():
            r, w = R[a], W[a]
            for c in b[2]:
                if c in base:
                    r |= R[c]; w |= W[c]
                else:
                    r = w = ALLM
            if r != R[a] or w != W[a]:
                R[a], W[a] = r, w
                changed = True
    return {a: (R[a] & LOCAL, W[a] & LOCAL) for a in base}


class Sums:
    def __init__(self, path):
        d = json.load(open(path))
        self.s = {int(k, 16): tuple(v) for k, v in d.items()}

    def get(self, addr):
        return self.s.get(addr, (LOCAL, LOCAL))


def _wb(m):
    return "".join(f"R->{r[0]}[{r[1]}]={r};" for r in names_of(m))


def _rl(m):
    return "".join(f"{r}=R->{r[0]}[{r[1]}];" for r in names_of(m))


def run_node(text, dirty, fnregs, sums, emit, stat=None, inject=None):
    """one lifted instruction: returns (text, dirty out). Events in text order; in a node with a branch the dirty set only grows (a call in one arm does not clean the other)."""
    simple = not _COMPLEX.search(text)
    out, pos = [], 0
    for kind, s, e, d in scan(text):
        if kind == "asg":
            dirty |= d & fnregs
            continue
        if kind == "rarr":
            raise ValueError("R-> in text")
        seg = text[pos:s]
        item = text[s:e]
        if kind == "call":
            rr, ww = sums.get(d)
            tail = _TAIL.match(text, e) is not None
            wb = dirty if tail else dirty & rr & fnregs
            rl = 0 if tail else ww & fnregs
        elif kind == "unk":
            tail = _TAIL.match(text, e) is not None
            wb = dirty
            rl = 0 if tail else fnregs
        elif kind == "fatal":
            wb, rl = dirty, 0
        else:       # ret
            wb, rl = dirty, 0
        if emit:
            out.append(seg + _wb(wb) + item + _rl(rl))
            if stat is not None:
                stat["wb"] += bin(wb).count("1"); stat["rl"] += bin(rl).count("1")
        if simple and kind in ("call", "unk"):
            dirty &= ~(wb | rl)
        pos = e
    if emit:
        out.append(text[pos:])
        return "".join(out), dirty
    return None, dirty


def pick(code, regs, nmax):
    """the nmax registers the text names most often (selective form: the others stay in the struct)"""
    cnt = {}
    for t in code:
        for r in _REGTOK.findall(t):
            cnt[r] = cnt.get(r, 0) + 1
    ranked = sorted((r for r in regs if r != "a7"), key=lambda r: -cnt.get(r, 0))
    return sorted(ranked[:nmax])


def convert(entry, code, regs, sums, stat=None, nmax=0):
    """code: the list of lifted instruction texts of one function (lift() output), regs: names the function uses. Returns (new code list, declaration text, locals) or None when the
    function cannot be converted."""
    locs = pick(code, regs, nmax) if nmax else [r for r in regs if r != "a7"]
    fnregs = mask_of(locs)
    n = len(code)
    for t in code:
        if "R->d" in t or "R->a" in t or "ISL_GL" in t:
            return None
    lab = {}
    for i, t in enumerate(code):
        for m in _LABDEF.finditer(t):
            lab[m.group(1)] = i
    succ = []
    for i, t in enumerate(code):
        s = {i + 1} if i + 1 < n else set()
        for m in _LABREF.finditer(t):
            j = lab.get(m.group(1))
            if j is not None:
                s.add(j)
        succ.append(s)
    IN = [0] * n
    work = [0]
    seen = set()
    OUT = [None] * n
    while work:
        i = work.pop()
        _, o = run_node(code[i], IN[i], fnregs, sums, False)
        if OUT[i] == o and i in seen:
            continue
        OUT[i] = o
        seen.add(i)
        for j in succ[i]:
            if IN[j] | o != IN[j] or j not in seen:
                IN[j] |= o
                work.append(j)
    out = []
    for i, t in enumerate(code):
        # a node the walk from the entry did not reach (an edge the text does not show) is taken as fully dirty: only more write backs
        din = IN[i] if i in seen else fnregs
        nt, _ = run_node(t, din, fnregs, sums, True, stat)
        if din:
            # P(a): the host runner's golden interrupt check reads the whole struct: PW writes the possibly modified registers first (empty on the Saturn)
            nt = re.sub(r"\bP\((0x[0-9a-f]+u)\);", lambda m: "PWB(%s,{%s});P(%s);" % (m.group(1), _wb(din), m.group(1)), nt, count=1)
        out.append(nt)
    tailwb = _wb(OUT[n - 1] if n and (n - 1) in seen else fnregs)
    decl = "".join(f"u32 {r}=R->{r[0]}[{r[1]}];" for r in locs)
    return out, decl, tailwb, locs
