#!/usr/bin/env python3
"""fit lane (2026-11-16): which (category, animation) pairs does the 68000 code ask for? Static scan of the disassembly sweep (aw_sweep.py output, 'ADDR mnemonic operands' lines) for calls and jumps to the two animation start
routines 0x135be and 0x135f6 (d0 = category x 2, d1 = animation x 2; both written to struct +0x60 and +0x61). For each call site the previous 14 lines inside the same straight run are searched for
'moveq #imm,d0' and 'moveq #imm,d1' (also 'move.w/b #imm,dN', 'clr.w dN'). Result classes: pair (both constant), cat (category constant, animation computed), none.
usage: fit_sel.py SWEEP.txt OUT.json    HOST evidence only: a computed animation number (strength, move table) shows as 'cat' and says nothing about which animations of that category."""
import re, sys, json, collections
lines = [l.rstrip("\n") for l in open(sys.argv[1])]
rx = re.compile(r"^([0-9a-f]{6}) (\S+)\s*(.*)$")
ins = []
for l in lines:
    m = rx.match(l)
    if m: ins.append((int(m.group(1), 16), m.group(2), m.group(3)))
def num(s):
    s = s.strip()
    neg = s.startswith("-"); s = s.lstrip("-")
    if s.startswith("#"): s = s[1:]
    if s.startswith("$"): v = int(s[1:], 16)
    else: v = int(s)
    return -v if neg else v
TG = {0x135be, 0x135f6}
out = []; stats = collections.Counter()
for i, (a, op, args) in enumerate(ins):
    if not (op.startswith(("jsr", "jmp", "bsr", "bra"))): continue
    m = re.match(r"\$([0-9a-f]+)(\.[lw])?$", args.strip())
    if not m or int(m.group(1), 16) not in TG: continue
    d = {0: None, 1: None}; brk = False
    for j in range(i - 1, max(0, i - 15), -1):
        b, op2, a2 = ins[j]
        if op2.startswith(("rts", "jmp", "bra")) and b != a: break      # previous straight run only
        mm = re.match(r"(moveq|move\.w|move\.b|move\.l)\s+#([-$0-9a-f]+),\s*d([01])$", op2 + " " + a2)
        if mm and d[int(mm.group(3))] is None:
            try: d[int(mm.group(3))] = num(mm.group(2)) & 0xffff
            except ValueError: pass
        mm = re.match(r"clr\.[wbl]\s+d([01])$", op2 + " " + a2)
        if mm and d[int(mm.group(1))] is None: d[int(mm.group(1))] = 0
        # a register overwritten by something non-constant after the constant is fine (we scan backwards, the nearest write wins); stop when a non-constant write to dN is seen first
        mm = re.match(r"\S+\s+.*,\s*d([01])$", op2 + " " + a2)
        if mm and d[int(mm.group(1))] is None and not re.match(r"(moveq|move\.[wbl]) #", op2 + " " + a2) and not op2.startswith(("cmp", "tst", "btst")):
            d[int(mm.group(1))] = "dyn"
    c, an = d[0], d[1]
    kind = "pair" if isinstance(c, int) and isinstance(an, int) else "cat" if isinstance(c, int) else "none"
    stats[kind] += 1
    out.append(dict(site=a, target=int(m.group(1), 16), kind=kind, cat=(c // 2 if isinstance(c, int) else None), anim=(an // 2 if isinstance(an, int) else None)))
json.dump(out, open(sys.argv[2], "w"))
print("call sites", len(out), dict(stats))
pairs = collections.Counter((o["cat"], o["anim"]) for o in out if o["kind"] == "pair")
cats = collections.Counter(o["cat"] for o in out if o["kind"] in ("pair", "cat"))
print("distinct const pairs", len(pairs), "categories seen", sorted(cats))
