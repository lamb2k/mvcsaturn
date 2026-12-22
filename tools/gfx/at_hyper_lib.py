"""arttier lane: shared log reader and attempt classifier (see at_hyper.py)."""
import collections
def load(log):
    S = collections.defaultdict(list); O = []; Lb = []; G = []
    for l in open(log):
        t = l.split()
        if not t: continue
        c = t[0]
        if c == "S": S[int(t[2])].append((int(t[1]), int(t[3]), int(t[4]), int(t[5], 16), int(t[6], 16), int(t[7]), int(t[8], 16)))
        elif c == "O": O.append((int(t[1]), int(t[2], 16), int(t[3]), t[4]))
        elif c == "L": Lb.append((int(t[1]), t[2]))
        elif c == "G": G.append((int(t[1]), int(t[2], 16), int(t[3], 16), [int(x, 16) for x in t[4:8]]))
    return S, O, Lb, G
def at(seq, f):
    cur = None
    for x in seq:
        if x[0] <= f: cur = x
        else: break
    return cur
def attempts(S, plan, span=270):
    """classify every attempt of the plan: on-point struct, level drop, entered (category, animation) list, character index (id / 2)"""
    A = plan["attempts"]
    tag_a = next((a for a in A if a["name"] == "tag_a"), None)
    out = []
    for a in A:
        if a["name"].startswith("tag"): seg = None
        seg = 0 if (tag_a is None or a["t_start"] < tag_a["t_start"]) else 1
        k = 0 if seg == 0 else 2
        tb = a["t_button"]
        before = at(S[k], tb - 1)
        lv0 = before[5] if before else 0
        cur = [x for x in S[k] if tb <= x[0] < tb + span]
        lvmin = min([x[5] for x in cur] + [lv0])
        ents = []
        for f, c, an, cursor, fp, lv, i in cur:
            if (c // 2, an // 2) not in [(e[1], e[2]) for e in ents]: ents.append((f - tb, c // 2, an // 2))
        ids = [x[6] for x in S[k] if tb - 200 < x[0] < tb + 200]
        a2 = dict(a); a2.update(seg=seg, k=k, hyper=lvmin < lv0 and not a["name"].startswith("tag"), lv=[lv0, lvmin], entries=ents, ci=(ids[0] // 2 if ids else None))
        out.append(a2)
    return out
