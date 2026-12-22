"""mvsum.py RUNDIR [NM.txt]: one line of the figures lane master reports for a Ymir run (MODELLED-YMIR): game ticks a second (60 / mean frames a tick), frames a tick
(median, p99; tick cycles / 477,273 per frame), ROM piece loads inside the window (end counters minus the counters at the window start), fatal code, and with NM.txt the
master profile split (mvprof.py). Needs RUNDIR/an.json (mvan.py --from-fight 300 --json) and the run's .out file next to it."""
import json, os, re, ast, subprocess, sys
run = sys.argv[1].rstrip("/\\"); FR = 477273.0
a = json.load(open(run + "/an.json")); m = a["master"]
out = open(run + ".out", errors="ignore").read().splitlines()
def arr(tag):
    r = None
    for l in out:
        if (" " + tag + " [") in l:
            r = ast.literal_eval(l.split(tag, 1)[1].strip())
    return r
r0, r1 = arr("sat_romd_at_reset"), arr("sat_romd")
dem = (r1[1] - r0[1]) if r0 and r1 else None; pre = (r1[2] - r0[2]) if r0 and r1 else None; ev = (r1[3] - r0[3]) if r0 and r1 else None
dbg = [l for l in out if "sat_dbg" in l and "stage=1 " in l]
fat = re.search(r"fatal=(\w+)", dbg[-1]).group(1) if dbg else "?"
om = re.search(r"opx_miss=(\d+)", dbg[-1]).group(1) if dbg else "?"
print("%-14s ticks/s %5.1f | frames/tick mean %.2f median %.2f p90 %.2f p99 %.2f max %.1f | vblanks %d | pictures/s %.1f late30 %.1f%% | window ROM loads: demand %s prefetch %s evict %s | fatal %s opx_miss %s" % (
    os.path.basename(run), 60 / m["busy_mean"], m["busy_mean"], m["tick_p50"] / FR, m["tick_p90"] / FR, m["tick_p99"] / FR, m["tick_max"] / FR, a["vblanks"], a["pictures"]["per_second"], a["cadence"]["late30_pct"], dem, pre, ev, fat, om))
if len(sys.argv) > 2:
    here = os.path.dirname(os.path.abspath(__file__))
    print(subprocess.run([sys.executable, "-I", here + "/mvprof.py", run, sys.argv[2]], capture_output=True, text=True).stdout)
