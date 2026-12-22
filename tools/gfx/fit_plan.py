#!/usr/bin/env python3
"""fit lane (2026-11-16): a "moves" lab route for tools/gfx/at_tap.lua (same files as at_plan.py: .route .labels .pokes .plan.json). It plays every basic move of the fighter on point, then tags
and plays them for the second fighter: six normals standing, crouching, jumping (neutral, forward), walking forward and back with each button, the same at close range (walk in first),
throws (forward or back with the strong punch, strong kick, light punch plus light kick), taunt, the three partner call inputs. Pad inputs only; the diagnostic pokes are the ones at_plan.py makes
(health, timer, start places). Use: fit_plan.py --menu MENU.route --f0 F0 --out DIR --name moves"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_plan as P

BTNS = [("LP", P.b1), ("MP", P.b2), ("HP", P.b3), ("LK", P.b4), ("MK", P.b5), ("HK", P.b6)]

def act(p, name, pre, w, hold=6, wait=70, close=False):
    """pre: list of (word, frames) before the button word; close = walk in first"""
    P.reset(p)
    p.label("pre_" + name); p.idle(20)
    if close:
        p.word(P.R, 105); p.idle(2)
    p.label("cmd_" + name); t0 = p.t
    for ww, n in pre: p.word(ww, n)
    p.word(w, hold); tb = p.t - hold
    p.label("run_" + name)
    p.idle(wait)
    p.attempts.append(dict(name=name, t_start=t0, t_button=tb, t_end=p.t))

def seg(p, s):
    p.seg = s
    for close in (False, True):
        c = "c" if close else "f"
        for bn, bw in BTNS:
            act(p, "s%d_%s_stand_%s" % (s, c, bn), [], bw, close=close)
            act(p, "s%d_%s_crouch_%s" % (s, c, bn), [(P.D, 4)], P.D | bw, close=close)
            act(p, "s%d_%s_fwd_%s" % (s, c, bn), [(P.R, 3)], P.R | bw, close=close)
            act(p, "s%d_%s_back_%s" % (s, c, bn), [(P.L, 3)], P.L | bw, close=close)
        for bn, bw in BTNS:
            act(p, "s%d_%s_air_%s" % (s, c, bn), [(P.U, 4), (P.U | P.R, 14)], P.U | P.R | bw, wait=120, close=close)
            act(p, "s%d_%s_airn_%s" % (s, c, bn), [(P.U, 18)], P.U | bw, wait=120, close=close)
        for nm, w in [("throwF_HP", P.R | P.b3), ("throwB_HP", P.L | P.b3), ("throwF_HK", P.R | P.b6), ("throwB_HK", P.L | P.b6), ("throwF_LPLK", P.R | P.b1 | P.b4),
                      ("throwB_LPLK", P.L | P.b1 | P.b4), ("throw_MPMK", P.b2 | P.b5), ("throw_LPLK", P.b1 | P.b4)]:
            act(p, "s%d_%s_%s" % (s, c, nm), [], w, close=close, wait=140)
    for nm, w in [("taunt", P.START), ("assist_D_B5", P.D | P.b5), ("assist_U_B5", P.U | P.b5), ("assist_B1B2B4", P.b1 | P.b2 | P.b4),
                  ("assist_B5", P.b5), ("assist_B4B5", P.b4 | P.b5)]:
        act(p, "s%d_%s" % (s, nm), [], w, wait=200)

def build(a):
    p = P.Plan(a.f0 + a.start_delay)
    p.labels.append((a.f0, "prefight")); p.label("intro")
    P.reset(p); p.idle(1)
    seg(p, 0)
    p.label("pre_tag_a"); p.idle(30)
    p.label("cmd_tag_a"); t0 = p.t; p.word(P.b3 | P.b6, 8); p.label("run_tag_a"); p.idle(160)
    p.attempts.append(dict(name="tag_a", t_start=t0, t_button=t0, t_end=p.t))
    p.label("second_on_point")
    seg(p, 1)
    return p

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--menu", required=True); ap.add_argument("--f0", type=int, required=True)
    ap.add_argument("--start-delay", type=int, default=420)
    ap.add_argument("--out", required=True); ap.add_argument("--name", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    p = build(a)
    P.write(p, a.menu, a.f0, a.out, a.name)
    print(a.name, "frames", a.f0, "->", p.t, "attempts", len(p.attempts))
