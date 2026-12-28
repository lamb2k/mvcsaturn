#!/usr/bin/env python
# Origin: adapted from the owner's AvP tool tools/learn_cfg68k.py (AvP release-beta worktree). Retargeted to MvC (4 MB program, work RAM 0xff0000). Derived output goes to MVC_CODE_OUT only.
"""Recursive-descent code map of the private decrypted avspu program, plus style census.

usage: learn_cfg68k.py build     writes MVC_CODE_OUT/cfg_MODE.json (ROM-derived, stays on this PC)
       learn_cfg68k.py style     compiled-C versus hand-assembly census over reachable code
Roots: reset/IRQ/trap vectors, plus any extra roots listed in MVC_CODE_OUT/roots.txt.
Follows branches, calls, and pc-relative jump tables. Dispatch through RAM or through object
fields cannot be followed, so reachable is a lower bound; unresolved sites are counted.
"""
import collections
import json
import os
import pathlib
import re
import struct
import sys

import capstone

DUMPS = pathlib.Path(os.environ["MVC_DUMPS"])
OP = (DUMPS / "ops.bin").read_bytes()      # opcode view (decrypted for fetch)
PR = (DUMPS / "prog.bin").read_bytes()     # data view
OUT = pathlib.Path(os.environ["MVC_CODE_OUT"])
MD = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_M68K_000 | capstone.CS_MODE_BIG_ENDIAN)
ROM_END = 0x400000
HERE = pathlib.Path(__file__).parent
CODE_END = 0x100000   # the opcode view differs from the data view only below 1 MB
COND = {"beq", "bne", "bcc", "bcs", "bhi", "bls", "bge", "blt", "bgt", "ble", "bpl", "bmi", "bvc", "bvs",
        "bhs", "blo"}


def insn(a):
    if a < 0 or a + 2 > ROM_END or a & 1:
        return None
    for i in MD.disasm(OP[a:a + 12], a, 1):
        return i
    return None


def be16(a):
    return struct.unpack(">H", OP[a:a + 2])[0]


def sbe16(a):
    return struct.unpack(">h", OP[a:a + 2])[0]


def hexval(s):
    m = re.search(r"\$([0-9a-f]+)", s)
    return int(m.group(1), 16) if m else None


def base(m):
    return m.split(".")[0]


def plausible(a):
    i = insn(a)
    return i is not None


def static_prev(a, n=4):
    """Up to n instructions that end exactly at a, found by decoding backwards over sizes 2..10 (a jump reached first by a branch has no
    flow-local history). Ambiguous splits take the nearest decode that chains; the table patterns only need the last two or three."""
    out = []
    while len(out) < n:
        for sz in (2, 4, 6, 8, 10):
            i = insn(a - sz)
            if i is not None and i.size == sz and not i.mnemonic.startswith("dc."):
                out.insert(0, i)
                a -= sz
                break
        else:
            break
    return out


# Table bounds (runtime lane 2). TCUT: word-offset table start -> number of entries, from trim_cuts() (a table ends where decoded code starts); persisted in MVC_CODE_OUT/table_cuts.json so the lifter,
# which calls table_from_prev() again for computed jumps, sees the same tables as the code map.
TCUT = {}
_TCF = OUT / "table_cuts.json"
if _TCF.exists() and os.environ.get("CFG_NOCUT") != "1":
    TCUT = {int(k, 16): v for k, v in json.load(open(_TCF)).items()}


def table_offsets_why(t, limit=256, img=None, nocut=False):
    """Word-offset table relative to its own start: (targets, why, entries). Ends at the lowest target (the first handler follows the table), a cut from trim_cuts(), a word
    that is 0 / odd / out of the program / not decodable, or the limit. why names which. img: view the entries are read from (opcode view for pc-relative reads, data view
    for register-indirect reads)."""
    out, low = [], ROM_END
    p = t
    why = "limit"
    cut = TCUT.get(t) if img is None and not nocut else None
    while len(out) < limit:
        if p >= low:
            why = "lowest target"
            break
        if cut is not None and len(out) >= cut:
            why = "code starts"
            break
        v = struct.unpack(">h", (OP if img is None else img)[p:p + 2])[0]
        tgt = t + v
        if v == 0:
            why = "zero word"
            break
        if tgt & 1 or tgt < 0x400 or tgt >= ROM_END:
            why = "target out of program"
            break
        if not plausible(tgt):
            why = "target not code"
            break
        out.append(tgt)
        if v > 0:                      # a backward target is legal and says nothing about where the table ends
            low = min(low, tgt)
        p += 2
    return out, why, len(out)


def table_offsets(t, limit=256, img=None):
    return table_offsets_why(t, limit, img)[0]


def table_offsets_raw(t, limit=64):
    """First-level words (opcode view, pc-relative reads) of a two-level table, the offsets as read; 0 means no entry. Ends at the lowest
    second-level base reached, so the second-level tables are not read as first-level words."""
    out, p, low = [], t, ROM_END
    while p < low and len(out) < limit:
        v = sbe16(p)
        if v < 0 or v & 1 or t + v >= ROM_END:
            break
        out.append(v)
        if v > 0:
            low = min(low, t + v)
        p += 2
    return out


def table_longs(t, limit=256, img=None):
    img = OP if img is None else img      # pc-relative reads go through the opcode view, register-indirect reads through the data view
    out, p = [], t
    while len(out) < limit:
        v = struct.unpack(">I", img[p:p + 4])[0]
        if v == 0 or v & 1 or v >= ROM_END or not plausible(v):
            break
        out.append(v)
        p += 4
    return out


def vectors():
    roots = {}
    for n in [1, 2, 3, 4, 5, 6, 7, 8, 9] + list(range(24, 32)) + list(range(32, 48)):
        v = struct.unpack(">I", (OP if n < 2 else PR)[n * 4:n * 4 + 4])[0]   # reset words come from the opcode view, the rest from the data view
        if 0 < v < ROM_END and not v & 1:
            roots[v] = f"vec{n}"
    return roots


def validates(a, cap=500):
    """Linear decode from a must reach a terminator with no undecodable word."""
    n = 0
    while n < cap:
        i = insn(a)
        if i is None or i.mnemonic.startswith("dc."):
            return False
        if base(i.mnemonic) in ("rts", "rte", "rtr", "bra", "jmp"):
            return True
        a += i.size
        n += 1
    return False


def walk(root, seen_i, interior):
    """Direct flow only from root. Returns its instruction map, or None if it collides with accepted code."""
    out = {}
    work = [root]
    while work:
        a = work.pop()
        while a not in out and a not in seen_i:
            if a in interior:
                return None
            i = insn(a)
            if i is None or i.mnemonic.startswith("dc."):
                return None
            for k in range(a + 2, a + i.size, 2):
                if k in seen_i:
                    return None
            out[a] = i.size
            m = base(i.mnemonic)
            ops = i.op_str
            if m in ("bra", "bsr") or m in COND or m.startswith("db"):
                t = hexval(ops.split(",")[-1])
                if t is not None:
                    work.append(t)
            elif m in ("jsr", "jmp") and re.fullmatch(r"\$[0-9a-f]+(\.[lw]|\(pc\))?", ops.strip()):
                work.append(hexval(ops))
            if m in ("bra", "jmp", "rts", "rte", "rtr", "stop", "illegal"):
                break
            a += i.size
    return out


def filter_roots(certain, scanned):
    """Boundary rule: a scanned root must not overlap code already accepted. A bad split never joins the target list."""
    seen_i, interior = {}, set()
    def accept(w):
        for a, n in w.items():
            seen_i[a] = n
            for k in range(a + 2, a + n, 2):
                interior.add(k)
    for r in certain:
        w = walk(r, seen_i, interior)
        if w:
            accept(w)
    kept, dropped = {}, 0
    order = sorted(scanned, key=lambda r: (0 if "abs" in scanned[r] else 1 if "bsr" in scanned[r] else 2, r))
    for r in order:
        w = walk(r, seen_i, interior)
        if w is None:
            dropped += 1
            continue
        accept(w)
        kept[r] = scanned[r]
    print(f"scan roots kept {len(kept)}, dropped for overlap {dropped}")
    return kept


def scan_roots():
    """Raw scan of the encrypted-region opcode image for call/jump absolutes and pointer tables.
    Accepts a target only if linear decode from it terminates cleanly. Tier: scan, not proof."""
    roots = {}
    for p in range(0, CODE_END - 6, 2):
        w = be16(p)
        if w in (0x4eb9, 0x4ef9):
            v = struct.unpack(">I", OP[p + 2:p + 6])[0]
            if 0x400 <= v < CODE_END and not v & 1 and validates(v):
                roots[v] = "scan_abs"
        if w in (0x6100,):
            v = p + 2 + sbe16(p + 2)
            if 0x400 <= v < CODE_END and not v & 1 and validates(v) and validates(p + 4):
                roots[v] = "scan_bsr"
    # long pointer tables of 3+ code targets, in either image
    for img, name in ((OP, "op"), (PR, "pr")):
        p = 0x400
        while p < ROM_END - 12:
            run = []
            q = p
            while q < ROM_END - 4:
                v = struct.unpack(">I", img[q:q + 4])[0]
                if not (0x400 <= v < CODE_END) or v & 1 or not validates(v):
                    break
                run.append(v)
                q += 4
            if len(run) >= 3:
                for v in run:
                    roots[v] = "scan_table_" + name
                p = q
            else:
                p += 2
    return roots


MODE = os.environ.get("CFG_MODE", "full")   # certain: vectors + direct flow + resolved tables; full: + scanned roots + code pointers; dyn: full + MAME-executed targets


def build(depth=0):
    roots = vectors()
    auto = set()
    if (OUT / "roots_auto.txt").exists() and depth:
        auto = {int(x, 16) for x in (OUT / "roots_auto.txt").read_text().split()}
        roots.update({v: "auto" for v in auto})
    # Task entries in code are found as lea/move pointers; add immediates that look like code on demand
    extra = OUT / "roots.txt"
    if extra.exists():
        for line in extra.read_text().split():
            roots[int(line, 16)] = "extra"
    if MODE == "dyn" and (OUT / "dynroots.txt").exists():
        for x in (OUT / "dynroots.txt").read_text().split():
            roots[int(x, 16)] = "dyn"
    if MODE != "certain":
        roots.update(filter_roots(list(roots), scan_roots()))
    deny = HERE / "roots_deny.txt"          # manual, survives regeneration: scanned roots reviewed as data decoded as code (address, reason)
    if deny.exists():
        for line in deny.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                roots.pop(int(line.split()[0], 16), None)
    manual = HERE / "roots_manual.txt"      # manual roots (address, reason): code the scans and traces cannot see
    if manual.exists():
        for line in manual.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                roots[int(line.split()[0], 16)] = "manual"
    work = [r for r in roots if r < CODE_END]
    func_entries = {r for r in roots if r < CODE_END}
    seen = {}
    unresolved = collections.Counter()
    unres_sites = []
    tables = {}
    leas = {}
    while work:
        a = work.pop()
        prev = []
        while a not in seen:
            if a >= CODE_END:         # nothing fetched at or above 1 MiB in any route (max fetch 0xde5d4): data, not code
                unresolved["above_code_data"] += 1
                break
            i = insn(a)
            if i is None:
                unresolved["undecodable"] += 1
                break
            m, ops = base(i.mnemonic), i.op_str
            seen[a] = i.size
            nxt = a + i.size
            stop = False
            if m in ("bra", "bsr", "jsr", "jmp") or m in COND or m.startswith("db"):
                pcidx = re.search(r"\$([0-9a-f]+)\(pc,\s*([ad]\d)", ops)
                target = None
                if m in ("bra", "bsr") or m in COND or m.startswith("db"):
                    target = hexval(ops.split(",")[-1])
                elif re.fullmatch(r"\$[0-9a-f]+(\.[lw])?", ops.strip()):
                    target = hexval(ops)
                elif re.fullmatch(r"\$[0-9a-f]+\(pc\)", ops.strip()):
                    target = hexval(ops)
                if target is not None:
                    work.append(target)
                    if m in ("bsr", "jsr", "jmp"):
                        func_entries.add(target)
                elif pcidx:
                    t = int(pcidx.group(1), 16)
                    pr = (prev or static_prev(a, 1) or [None])[-1]
                    if pr is not None and f"${t:x}(pc" in pr.op_str and pr.mnemonic.startswith("move.w"):
                        tg = table_offsets(t)      # move.w T(pc,dn),dm; jmp T(pc,dm)
                    else:
                        tg = [t2 for t2 in table_bra(t)]
                    if tg:
                        tables[t] = tg
                        work.extend(tg)
                        func_entries.update(tg) if m == "jsr" else None
                    else:
                        unresolved["pc_table_empty"] += 1
                        unres_sites.append((a, m + "_pctable", ops))
                else:
                    r = table_from_prev(prev if len(prev) >= 3 else static_prev(a, 6), ops)
                    if r:
                        tables[r[0]] = r[1]
                        work.extend(r[1])
                        func_entries.update(r[1])
                    else:
                        unresolved[f"{m}_indirect"] += 1
                        unres_sites.append((a, m, ops))
                if m in ("bra", "jmp"):
                    stop = True
            elif m in ("rts", "rte", "rtr", "stop", "illegal"):
                stop = True
            elif m == "trap" and hexval(ops.replace("#", "$")) in (1, 2, 9):
                stop = True          # task exit traps do not return
            # code pointers loaded into registers (task entries, callbacks)
            if m in ("lea", "move", "movea", "pea"):
                v = hexval(ops.split(",")[0])
                if v is not None and "#" in ops.split(",")[0] and 0x400 <= v < ROM_END and not v & 1 and i.size >= 6:
                    leas[v] = a
                if m == "lea" and v is not None and 0x400 <= v < ROM_END:
                    leas.setdefault(v, a)
            prev.append(i)
            prev = prev[-6:]
            if stop:
                break
            a = nxt
    # Second and later passes: follow validated immediate/lea code pointers, as scan tier
    followed = [v for v in leas if v not in seen and validates(v)]
    if followed and depth < 6 and MODE != "certain":
        (OUT / "roots_auto.txt").write_text(" ".join(f"{v:x}" for v in sorted(set(followed) | auto)))
        return build(depth + 1)
    insns = sum(1 for _ in seen)
    size = sum(seen.values())
    print(f"reachable: {insns} instructions, {size} bytes; functions {len(func_entries)}; tables {len(tables)}")
    print("unresolved:", dict(unresolved))
    print(f"immediate/lea ROM pointers not yet followed: {sum(1 for v in leas if v not in seen)}")
    json.dump(dict(seen={f"{k:x}": v for k, v in seen.items()}, funcs=sorted(func_entries),
                   tables={f"{k:x}": v for k, v in tables.items()},
                   leas={f"{k:x}": v for k, v in leas.items()}),
              open(OUT / f"cfg_{MODE}.json", "w"))
    (OUT / f"unresolved_{MODE}.txt").write_text(chr(10).join(f"{a:x} {m} {o}" for a, m, o in sorted(unres_sites)))


def table_bra_slots(t, limit=256):
    """jmp T(pc,dn) where T holds bra instructions: [(byte offset, target)]. A one-word bra.b followed by a nop fills a four-byte slot
    (the usual padding for a table indexed by 4 * n); a bra.w or jmp fills its own size."""
    out, p = [], t
    while len(out) < limit:
        i = insn(p)
        if i is None or base(i.mnemonic) not in ("bra", "jmp"):
            break
        v = hexval(i.op_str)
        if v is None:
            break
        out.append((p - t, v))
        n = insn(p + i.size)
        p += 4 if (i.size == 2 and n is not None and base(n.mnemonic) == "nop") else i.size
    return out


def table_bra(t, limit=256):
    """jmp T(pc,dn) where T holds bra instructions."""
    return [v for _, v in table_bra_slots(t, limit)]


def table_from_prev(prev, ops):
    """movea.l T(pc,dn),an / lea T,an + movea.l (an,dn),am ; jmp|jsr (am)"""
    r = re.search(r"\(a(\d)\)", ops) or re.fullmatch(r"\(a(\d),\s*d1\.w\)", ops.strip())
    if not r:
        return None
    # lea T(pc),aK ; move.w (aK,dM.w),d1 ; jmp (aK,d1.w): word offsets from T (one level), or two levels when aK came from
    # lea T1(pc,dX.w),aK after move.w T1(pc,dX.w),dX: first-level offsets name second-level bases. Data-view reads, bounded as table_offsets.
    if re.fullmatch(r"\(a\d,\s*d1\.w\)", ops.strip()) and len(prev) >= 2 and prev[-1].mnemonic.startswith("move.w")             and re.fullmatch(r"\(a" + r.group(1) + r",\s*d\d\.w\),\s*d1", prev[-1].op_str):
        for k in range(len(prev) - 2, -1, -1):
            p = prev[k]
            m1 = re.fullmatch(r"\$([0-9a-f]+)\(pc\),\s*a" + r.group(1), p.op_str)
            m2 = re.fullmatch(r"\$([0-9a-f]+)\(pc,\s*d\d\.w\),\s*a" + r.group(1), p.op_str)
            if p.mnemonic.startswith("lea") and m1:
                t = int(m1.group(1), 16)
                tg = table_offsets(t, img=PR)
                if tg:
                    return (t, tg)
                break          # not a one-level word-offset table (e.g. long pointers to second-level tables, resolved below)
            if p.mnemonic.startswith("lea") and m2:
                t1 = int(m2.group(1), 16)
                bases = [t1 + o for o in table_offsets_raw(t1) if o]
                tg, tb = [], {}
                for b in bases:
                    sub = table_offsets(b, img=PR)
                    tg += sub
                    tb[b] = sub
                return (t1, sorted(set(tg))) if tg else None
    # lea T(pc),aK ; movea.l (aK,dM.w),aK ; ... move.w (aK,dX.w),d1 ; jsr|jmp (aK,d1.w): long pointers to word-offset tables
    if re.fullmatch(r"\(a\d,\s*d1\.w\)", ops.strip()) and len(prev) >= 3:
        k = r.group(1)
        for j, p in enumerate(prev):
            if p.mnemonic.startswith("movea.l") and re.fullmatch(r"\(a" + k + r",\s*d\d\.w\),\s*a" + k, p.op_str) and j >= 1                     and prev[j - 1].mnemonic.startswith("lea") and re.fullmatch(r"\$[0-9a-f]+\(pc\),\s*a" + k, prev[j - 1].op_str):
                t = hexval(prev[j - 1].op_str)
                bases, q = [], t          # first level: pointers to second-level tables near T (data, so no code plausibility); ends at the lowest base
                while q < min([t + 0x400] + bases) and len(bases) < 64:
                    v = struct.unpack(">I", PR[q:q + 4])[0]
                    if v & 1 or not t <= v < t + 0x400:
                        break
                    bases.append(v)
                    q += 4
                tg = []
                for b in bases:
                    tg += table_offsets(b, img=PR)
                return (t, sorted(set(tg))) if tg else None
    # lea T(pc),aK ; movea.l (aK,dM.w),aN ; jmp|jsr (aN): a table of code pointers at T (bounded by the first implausible entry)
    mv = re.fullmatch(r"\(a(\d),\s*[ad]\d\.w\),\s*a" + r.group(1), prev[-1].op_str) if prev and prev[-1].mnemonic.startswith("movea.l") else None
    if mv:
        for p in reversed(prev[:-1]):
            m = re.fullmatch(r"\$([0-9a-f]+)(?:\(pc\)|\.l),\s*a" + mv.group(1), p.op_str)
            if m and p.mnemonic.startswith("lea"):
                t = int(m.group(1), 16)
                tg = table_longs(t, img=PR)
                return (t, tg) if tg else None
    for p in reversed(prev):
        m = re.search(r"\$([0-9a-f]+)\(pc,\s*[ad]\d[^)]*\),\s*a" + r.group(1), p.op_str)
        if m and p.mnemonic.startswith("movea.l"):
            t = int(m.group(1), 16)
            for off in (0, 4, 8):      # index 0 may be unused (the task kernel's table starts at index 4)
                tg = table_longs(t + off)
                if tg:
                    return (t + off, tg)
            return None
    # bsr|jsr X ; ... ; jmp|jsr (aK) where X is a short routine ending movea.l T(pc,dn),aK ; rts: the table T of code pointers (hostcheck2: site 0xb7c86)
    for p in reversed(prev):
        if base(p.mnemonic) in ("bsr", "jsr"):
            c = hexval(p.op_str)
            q = c
            for _ in range(12 if c is not None else 0):
                ci = insn(q)
                if ci is None:
                    break
                mm = re.search(r"\$([0-9a-f]+)\(pc,\s*[ad]\d[^)]*\),\s*a" + r.group(1) + "$", ci.op_str.strip())
                if mm and ci.mnemonic.startswith("movea.l"):
                    t = int(mm.group(1), 16)
                    tg = table_longs(t)
                    return (t, tg) if tg else None
                if base(ci.mnemonic) in ("rts", "rte", "bra", "jmp"):
                    break
                q += ci.size
    return None


def _word_tables(d):
    """The word-offset tables of a code map (cfg json dict): [(start, targets)], those that table_offsets() reads from the opcode or the data view (not bra slot, long pointer or two-level tables)."""
    out = []
    for ks, tg in d["tables"].items():
        t = int(ks, 16)
        if tg and (tg == table_offsets(t) or tg == table_offsets(t, img=PR)):
            out.append((t, tg))
    return out


GARBAGE_START = ("ori", "andi", "btst", "bchg", "bclr", "bset", "muls", "mulu", "divs", "divu", "illegal")       # first instruction of a table target that is a data word, not a handler (RUNTIME 76)


def trim_cuts(d):
    """A word-offset table ends where decoded code starts. The word after the last real entry is often the first instruction of the handler that follows (its opcode word reads as a small
    positive offset and passes the target tests), which adds one bogus case and one bogus function entry. For each word table: if the address of entry k (k >= 1) is the start of a decoded
    instruction (code map d) and k >= entries - 2 (and k >= 3 unless it is the last entry), the table has k entries (a longer over-read is reported by the audit, not cut). Tables whose own first word is decoded as code (a scanned root that starts in the table: the table bytes happen to decode, as at 0x94c) are
    left alone, since their decoded starts say nothing. Returns {table start: k} for the tables that shrink."""
    seen = {int(k, 16): v for k, v in d["seen"].items()}
    inside = set()
    for a, n in seen.items():
        inside.update(range(a + 2, a + n, 2))
    cuts = {}
    for t, tg in _word_tables(d):
        if t in seen or t in inside:
            continue
        for k in range(max(1, len(tg) - 2), len(tg)):          # one word over-read, or two with at least 3 entries kept: a scanned root that starts inside a table (0x826c6) makes decoded starts in the middle of it
            if t + 2 * k in seen and (k == len(tg) - 1 or k >= 3):
                nat, why, _ = table_offsets_why(t, nocut=True)
                if why == "lowest target":
                    # lane liftgap (RUNTIME 77): a table that ends at its lowest target (the first handler follows it) is exact, and a decoded start inside it is a bogus decode (0x3ff6c in the table at 0x3ff68, 0x7042e in
                    # 0x70428): cutting there dropped the last real entry (hidden Roll BADJUMP 0x3ff64, ladder L14 0x70424). Keep the entries (from the cut candidate on) whose targets start like code; only a garbage target (a data word that
                    # decodes as ori and the like) ends the table early.
                    kk = k
                    for x in nat[k:]:
                        i = insn(x)
                        if i is None or base(i.mnemonic) in GARBAGE_START or not validates(x):
                            break
                        kk += 1
                    if kk < len(nat):
                        cuts[t] = max(1, kk)
                    break
                cuts[t] = k
                break
    return cuts


def build_trim():
    """build(), then trim the word tables against the decoded code and build again (once), so a table never reads the code that follows it. CFG_NOCUT=1: the old behaviour."""
    build()
    if os.environ.get("CFG_NOCUT") == "1":
        return
    cuts = trim_cuts(json.load(open(OUT / f"cfg_{MODE}.json")))
    old = dict(TCUT)
    if cuts and cuts != old:
        TCUT.clear()
        TCUT.update(cuts)
        _TCF.write_text(json.dumps({f"{k:x}": v for k, v in sorted(cuts.items())}))
        print(f"table cuts: {len(cuts)} word tables end where code starts; building again")
        build()


def bound_evidence(a, idx_reg, prev):
    """Index bound from the code before a table jump: (max byte index, kind) from andi / cmpi on the index register, scaled by add.w d,d / lsl before it; None when the register is loaded
    from memory or a constant (a state byte: no bound in the code)."""
    scale = 1
    guard = None
    for p in reversed(prev):
        m = p.mnemonic
        mm = re.fullmatch(r"#\$([0-9a-f]+),\s*" + idx_reg, p.op_str)
        if m.startswith("andi") and mm:
            return (int(mm.group(1), 16) * scale, "and")
        if m.startswith("cmpi") and mm:
            guard = (int(mm.group(1), 16) * scale, "cmp")
            continue
        if re.fullmatch(idx_reg + r",\s*" + idx_reg, p.op_str) and m.startswith("add"):
            scale *= 2
            continue
        if m.startswith("lsl") and re.fullmatch(r"#\$([0-9a-f]+),\s*" + idx_reg, p.op_str):
            scale *= 1 << int(re.match(r"#\$([0-9a-f]+)", p.op_str).group(1), 16)
            continue
        if re.search(r"(^|,)\s*" + idx_reg + r"$", p.op_str) and not m.startswith(("cmp", "tst", "btst")):
            break          # loaded or changed some other way
    return guard


def tables_audit():
    """Audit of every pc-relative table jump or call in the code map (tools/code/cfg68k.py tables): how many entries were recovered, why the table ended, whether the code before the
    jump bounds the index, and whether the entry count agrees. Writes OUT/tables_audit.json and prints the summary. A site whose table is cut by a bad entry (zero word, target not code)
    while the code after the table is not decoded code is listed as open: the table may be longer."""
    d = json.load(open(OUT / f"cfg_{MODE}.json"))
    seen = {int(k, 16): v for k, v in d["seen"].items()}
    tables = {int(k, 16): v for k, v in d["tables"].items()}
    rows, cnt = [], collections.Counter()
    for a in sorted(seen):
        i = insn(a)
        m = base(i.mnemonic)
        if m not in ("jmp", "jsr"):
            continue
        pc = re.search(r"\$([0-9a-f]+)\(pc,\s*([ad]\d)", i.op_str)
        if not pc:
            continue
        t = int(pc.group(1), 16)
        tg = tables.get(t)
        if tg is None:
            cnt["no table"] += 1
            continue
        prev = static_prev(a, 8)
        last = prev[-1] if prev else None
        idx = pc.group(2)
        if last is not None and last.mnemonic.startswith("move.w") and f"${t:x}(pc" in last.op_str:
            mi = re.search(r"\(pc,\s*(d\d)\.w\)", last.op_str)
            idx = mi.group(1) if mi else idx
        slots = table_bra_slots(t)
        if slots and [v for _, v in slots] == list(tg):
            kind, step, why = "bra slots", 4, "next word is not a branch"
        else:
            tg2, why, n = table_offsets_why(t)
            kind, step = ("word", 2) if tg2 == list(tg) else ("other", 2)
            if kind == "other":
                tg3, why3, _ = table_offsets_why(t, img=PR)
                kind = "word (data view)" if tg3 == list(tg) else "other"
                why = why3 if kind != "other" else "n/a"
        ev = bound_evidence(a, idx, prev)
        n = len(tg)
        status = "no bound in code"
        if ev:
            need = ev[0] // step + 1
            status = "agrees" if need == n else ("bound says more entries" if need > n else "bound says fewer entries")
            if ev[1] == "cmp" and need < n:
                status = "agrees (guard above, table longer)"
        open_end = kind in ("word", "word (data view)") and why in ("zero word", "target not code", "target out of program") and (t + 2 * n) not in seen
        rows.append(dict(site=f"{a:x}", table=f"{t:x}", kind=kind, entries=n, ended=why, bound=(ev[0] if ev else None), bound_kind=(ev[1] if ev else None), status=status, open_end=open_end))
        cnt[kind + " / " + why] += 1
        cnt["bound: " + status] += 1
        cnt["open end"] += int(open_end)
    json.dump(rows, open(OUT / "tables_audit.json", "w"), indent=0)
    print(f"{len(rows)} table jump sites; tables {len(tables)}")
    for k, v in sorted(cnt.items()):
        print(f"  {k}: {v}")


def style():
    d = json.load(open(OUT / f"cfg_{MODE}.json"))
    addrs = sorted(int(k, 16) for k in d["seen"])
    funcs = set(d["funcs"])
    c = collections.Counter()
    prevm = None
    calls = 0
    after = 0
    ctop = collections.Counter()
    a5abs = 0
    for a in addrs:
        i = insn(a)
        m, ops = base(i.mnemonic), i.op_str
        c[m] += 1
        if m == "link":
            c["#link"] += 1
        if m == "movem":
            if "-(a7)" in ops:
                c["#movem_push"] += 1
        if prevm in ("jsr", "bsr"):
            calls += 1
            if (m in ("addq", "adda", "lea") and ops.rstrip().endswith("a7")) or "(a7)" in ops and m == "lea":
                after += 1
        if m in ("jsr", "bsr") and re.fullmatch(r"\$[0-9a-f]+\(pc\)", ops.strip()):
            nxt = insn(a + i.size)
            c["#jsr_pc"] += 1
            if nxt and base(nxt.mnemonic) == "nop":
                c["#jsr_pc_nop"] += 1
        if m == "jmp" and re.fullmatch(r"\$[0-9a-f]+\(pc\)", ops.strip()):
            nxt = insn(a + i.size)
            if nxt and base(nxt.mnemonic) == "nop":
                c["#jmp_pc_nop"] += 1
        if "(a5)" in ops:
            a5abs += 1
        prevm = m
    # fall-through entries: a call target directly preceded by a non-terminator
    fall = 0
    for f in funcs:
        for back in (2, 4, 6):
            if d["seen"].get(f"{f - back:x}") == back:
                i = insn(f - back)
                if base(i.mnemonic) not in ("rts", "rte", "bra", "jmp", "rtr"):
                    fall += 1
                break
    # results returned in condition codes: conditional branch directly after a call
    ccret = 0
    pushes = 0
    prev2 = None
    for a in addrs:
        i = insn(a)
        m = base(i.mnemonic)
        if prev2 in ("jsr", "bsr") and m in COND:
            ccret += 1
        if prev2 in ("jsr", "bsr") and m == "tst" and i.op_str.startswith("d0"):
            c["#tst_d0_after_call"] += 1
        if m in ("move", "pea") and i.op_str.rstrip().endswith("-(a7)"):
            pushes += 1
        prev2 = m
    print(f"cond branch directly after call {ccret}; tst d0 after call {c['#tst_d0_after_call']}; single pushes {pushes}")
    # tail jumps into the middle of another function's body
    print(f"instructions {len(addrs)} functions {len(funcs)}")
    print(f"link {c['link']}  unlk {c['unlk']}  movem-push {c['#movem_push']}")
    print(f"calls {calls}  stack cleanup right after call {after}")
    print(f"a5-relative operands {a5abs}")
    print(f"jsr pc-rel {c['#jsr_pc']}  of those followed by nop {c['#jsr_pc_nop']}; jmp pc-rel+nop {c['#jmp_pc_nop']}")
    print(f"call targets entered by fall-through {fall} of {len(funcs)}")
    print("top:", c.most_common(25))


if __name__ == "__main__":
    {"build": build_trim, "build_plain": build, "style": style, "tables": tables_audit}[sys.argv[1]]()
