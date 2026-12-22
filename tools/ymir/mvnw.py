#!/usr/bin/env python3
"""mvnw.py RUN... [--md]: one row a run for the nowait tables (lane nowait, RUNTIME 77; MODELLED-YMIR, a lower bound for a console).
Per run: game ticks a second S / S without the fight start hold / W (mvstall.py), pictures a second S / W, stalls over 2.5 frames and frames lost with the cause (waits fitted with `mvstall.py --cps auto`),
the share of the master's wait spins that came before the slave took the request (images with -DSAT_WLOG3), and the hand-off counts of the fight window (mvan.py, from 300 vblanks in): pictures handed, hand-off slots skipped
because the slave was busy (cadence miss60 + miss30), pictures abandoned, picture changes held 3 or more vblanks.
usage: python -I tools/ymir/mvnw.py RUN... [--md]"""
import sys, os, re, json, subprocess
T = os.path.dirname(os.path.abspath(__file__)) + "/"


def py(args):
    return subprocess.run([sys.executable, "-I"] + args, capture_output=True, text=True).stdout


def row(run):
    run = run.rstrip("/")
    st = py([T + "mvstall.py", run, "--cps", "auto"])
    r = {"run": os.path.basename(run)}
    m = re.search(r" S: .* gtick ([\d.]+) a second, PIC ([\d.]+)", st)
    if not m: return r
    r["gS"], r["pS"] = m.groups()
    m = re.search(r"S without the fight start hold .* gtick ([\d.]+) a second", st); r["gSn"] = m.group(1) if m else "-"
    m = re.search(r" W: .* gtick ([\d.]+) a second, PIC ([\d.]+)", st); r["gW"], r["pW"] = m.groups()
    m = re.search(r"whole fight window: (\d+) stalls, (\d+) frames lost", st); r["stalls"], r["lost"] = m.groups()
    sec = st.split("whole fight window")[1].split("slave pick up")[0].split("pool pages")[0]
    c = {}
    for l in sec.splitlines()[1:]:
        m = re.match(r"\s+(.+?)\s{2,}(\d+) stalls\s+(\d+) frames lost", l)
        if m: c[m.group(1).split(" (")[0].split(" +")[0]] = int(m.group(3))
    r["rom"] = c.get("rom_fetch", 0); r["ovl"] = c.get("ovl_load", 0); r["other"] = sum(v for k, v in c.items() if k not in ("rom_fetch", "ovl_load"))
    sp = pk = 0
    for m in re.finditer(r"(\d+) waits\s+(\d+) spins.*?(\d+) spins before the pick up", st): sp += int(m.group(2)); pk += int(m.group(3))
    r["pick"] = "%.0f" % (100.0 * pk / sp) if sp else "-"
    an = py([T + "mvan.py", run, "--from-fight", "300"])
    try:
        j = json.loads(an[an.index("{"):])
        cd = j.get("cadence", {})
        r["hands"] = cd.get("hands60", 0) + cd.get("hands30", 0); r["skip"] = cd.get("miss60", 0) + cd.get("miss30", 0); r["aband"] = cd.get("abandoned", 0)
        r["held3"] = sum(cd.get("shown", [0] * 5)[2:])
    except Exception:
        pass
    return r


if __name__ == "__main__":
    md = "--md" in sys.argv
    runs = [a for a in sys.argv[1:] if not a.startswith("--")]
    cols = ["run", "gS", "gSn", "gW", "pS", "pW", "stalls", "lost", "rom", "ovl", "other", "pick", "hands", "skip", "aband", "held3"]
    if md:
        print("| " + " | ".join(cols) + " |"); print("|" + " --- |" * len(cols))
    for d in runs:
        r = row(d)
        print(("| " + " | ".join(str(r.get(c, "-")) for c in cols) + " |") if md else json.dumps(r))
