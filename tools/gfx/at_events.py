#!/usr/bin/env python3
"""arttier lane (MEASURED, MAME): timing of the non-hyper groups from at_tap.lua logs.  Usage: at_events.py <host-folder> <out.json> <team-dir>...
Per team dir (needs final.log/plan, ko.log, ko_t.log, timeover.log, menu_*/route.txt):
  intro   frames from the last pad press of the menu route and from fight start (mode 8) to the first cat 19 cursor write and to the first draw of a cat 19 only tile
  taunt   (final run) frames from Start to the cat 21 cursor write and to the first draw of a cat 21 only tile
  tag in  (final run) frames from the tag input to the incoming cat 25 write, to the first draw of a cat 25 only tile, and to the end of cat 25 (control back)
  win     (ko runs) frames from the hit point 0 sample, from the mode change, to the first cat 20 write and the first draw of a cat 20 only tile
  time    (timeover run) frames from timer byte 0 to the first cat 19..21 write of any fighter"""
import sys, os, json, pickle, collections, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_hyper_lib as HL
H, outj, teams = sys.argv[1], sys.argv[2], sys.argv[3:]
cats = pickle.load(open(os.path.join(H, "cats.pkl"), "rb"))
def excl(ci, c):
    ct = cats[ci]["cat_tiles"]; o = set()
    for k, v in ct.items():
        if k != c: o |= v
    return ct.get(c, set()) - o
def firstdraw(O, tiles, labels=None):
    best = None
    for f, t, pal, lab in O:
        if t in tiles and (labels is None or lab in labels or any(lab.startswith(x) for x in labels)):
            if best is None or f < best: best = f
    return best
def cur_first(S, k, cat, after=0):
    for f, c, an, cu, fp, lv, i in S[k]:
        if f >= after and c // 2 == cat: return f
    return None
res = {}
for td in teams:
    name = os.path.basename(td)
    r = {}
    # ids per slot from the hunt-free final log
    fl = os.path.join(td, "final.log")
    S, O, Lb, G = HL.load(fl); plan = json.load(open(os.path.join(td, "final.plan.json")))
    att = HL.attempts(S, plan); ci = {a["seg"]: a["ci"] for a in att if a["ci"] is not None}
    f0 = plan["f0"]
    menu = os.path.join(os.path.dirname(os.path.abspath(td)), "menu_" + name, "route.txt")
    presses = [int(l.split()[0]) for l in open(menu) if l.split() and l.split()[0].isdigit() and int(l.split()[0]) < f0 and int(l.split()[1]) != 0]
    lastpress = max(presses)
    for seg, k in ((0, 0), (1, 2)):
        c = ci.get(seg)
        if c is None: continue
        d = {}
        # intro: the fight start state of segment 0 only (both on the field at start are k0 and k2? only k0 plays intro)
        i19 = cur_first(S, k, 19, f0 - 5)
        t19 = firstdraw([o for o in O if o[3] == "prefight"] + [o for o in O if o[3] == "intro"], excl(c, 19))
        d["intro"] = dict(first_cursor=i19, first_draw=t19, from_fight_start=(i19 - f0) if i19 else None, draw_from_fight_start=(t19 - f0) if t19 else None, lead_from_last_menu_press=(t19 - lastpress) if t19 else None,
                          from_last_press_to_fight_start=f0 - lastpress, excl_kb=round(sum(cats[c]["blob"][x] for x in excl(c, 19)) / 1024, 1))
        for a in att:
            if a["seg"] != seg: continue
            tb = a["t_button"]
            if a["name"].startswith("taunt"):
                f = cur_first(S, k, 21, tb)
                T = excl(c, 21)
                fd = firstdraw([o for o in O if o[3] in ("cmd_" + a["name"], "run_" + a["name"])], T)
                d["taunt"] = dict(cursor_after=(f - tb) if f else None, first_draw_after=(fd - tb) if fd else None, excl_kb=round(sum(cats[c]["blob"][x] for x in T) / 1024, 1))
        res.setdefault(name, {})[str(c)] = d
    # tag: the outgoing fighter plays cat 25, the incoming one enters (first new animation after the input) and is back in cat 0 when it can be played
    for a in att:
        if a["name"] in ("tag_a", "tag_b"):
            inc_seg = 1 if a["name"] == "tag_a" else 0
            kin = 2 if inc_seg == 1 else 0; kout = 0 if kin == 2 else 2
            c = ci.get(inc_seg); tb = a["t_button"]
            seq = [(f - tb, cc // 2, an // 2) for f, cc, an, cu, fp, lv, i in S[kin] if tb <= f < tb + 200]
            first = seq[0] if seq else None
            back = next((d for d, cc, an in seq if cc == 0 and d > 20), None)
            outg = [(f - tb, cc // 2, an // 2) for f, cc, an, cu, fp, lv, i in S[kout] if tb <= f < tb + 200][:3]
            res.setdefault(name, {}).setdefault(str(c), {})["tag_in"] = dict(first_new_anim=first, back_to_idle_after=back, outgoing=outg)
    # win
    for base, seg in (("ko", 0), ("ko_t", 1)):
        lg = os.path.join(td, base + ".log")
        if not os.path.exists(lg): continue
        S2, O2, L2, G2 = HL.load(lg); pl = json.load(open(os.path.join(td, base + ".plan.json")))
        k = 0 if seg == 0 else 2
        c = ci.get(seg)
        m12 = next((g[0] for g in G2 if g[1] == 12), None)
        f20 = cur_first(S2, k, 20, pl["f0"])
        z = {}
        for l in open(lg):
            if l[0] == "H":
                t = l.split()
                if int(t[2]) in (1, 3) and int(t[3], 16) == 0 and int(t[1]) > pl["f0"] + 300 and int(t[2]) not in z: z[int(t[2])] = int(t[1])
        hp0 = max(z.values()) if len(z) == 2 else None
        T = excl(c, 20)
        fd = firstdraw(O2, T)
        res.setdefault(name, {}).setdefault(str(c), {})["win"] = dict(mode12=m12, first_cat20=f20, first_draw_cat20_only=fd, hp0_sample=hp0, cat20_after_mode12=(f20 - m12) if (f20 and m12) else None,
                                                                    cat20_after_hp0=(f20 - hp0) if (f20 and hp0) else None, excl_kb=round(sum(cats[c]["blob"][x] for x in T) / 1024, 1))
    lg = os.path.join(td, "timeover.log")
    if os.path.exists(lg):
        S3, O3, L3, G3 = HL.load(lg)
        t0 = next((g[0] for g in G3 if g[1] == 8 and g[2] == 0 and g[0] > plan["f0"] + 100), None)
        ents = [(f, k, c // 2) for k in range(4) for f, c, an, cu, fp, lv, i in S3[k] if c // 2 in (19, 20, 21) and f > (t0 or 0) - 50]
        modes = [(g[0], g[1]) for g in G3]
        res.setdefault(name, {})["timeover"] = dict(timer0=t0, entries=sorted(ents)[:6], modes=[m for m in modes if m[0] > plan["f0"]][:8])
json.dump(res, open(outj, "w"), indent=1)
for n, r in res.items():
    for c, d in r.items():
        print(n, c, json.dumps(d))
