"""Join cad242 master-side cadence to timed intervals by field.

Mode at interval start is contextual. Neither a request nor a cadence
sample proves the cause of a repeated picture.
"""
import argparse
from collections import Counter
import json
from pathlib import Path


def summarize(timed, cadence, fields=900, *, wait_windows=None):
    """Optionally join per-field wait_trace.summarize_many results.

    An uncovered interval may include uninstrumented work. Screen changes
    include HUD motion and do not establish successful fighter rendering.
    """
    rows = iter(timed)
    header = next(rows, "").split()
    if fields < 1 or not {"field", "tick", "pic", "req"} <= set(header):
        raise ValueError("invalid timed header or window")
    data = [dict(zip(header, line.split(), strict=True)) for line in rows]
    data = data[-fields-1:]
    if len(data) != fields + 1:
        raise ValueError("short window")
    if wait_windows is not None and (len(wait_windows) != fields or "pixels" not in header):
        raise ValueError("expected wait coverage and pixels")
    modes = {}
    for line in cadence:
        parts = list(map(int, line.split()))
        # field, seen, sequence, then Cad with seven parameters before mode
        if len(parts) != 24 or parts[10] not in (0, 1) or parts[0] in modes:
            raise ValueError("invalid cad242 sample")
        modes[parts[0]] = parts[10]
    counts = {"60": Counter(), "30": Counter()}
    switches = []
    for i, (a, b) in enumerate(zip(data, data[1:])):
        f = int(a["field"])
        if int(b["field"]) != f+1 or f not in modes or f+1 not in modes:
            raise ValueError("missing or unordered field")
        delta = int(b["pic"]) - int(a["pic"])
        if delta not in (0, 1) or int(b["tick"]) < int(a["tick"]):
            raise ValueError("counter discontinuity")
        mode = "30" if modes[f] else "60"
        counter = counts[mode]
        counter["fields"] += 1
        if wait_windows is not None:
            w = wait_windows[i]
            if (w["start"], w["end"]) != (f, f+1):
                raise ValueError("misaligned wait window")
            busy = sum(w["ticks"].values())
            if not 0 <= busy <= w["elapsed"] or w["elapsed"] <= 0:
                raise ValueError("invalid wait duration")
            changed = a["pixels"] != b["pixels"]
            key = "changed" if changed else "held"
            key += "_wait" if busy else "_no_wait"
            step = int(b["tick"]) - int(a["tick"])
            key += "_catchup" if step > 1 else "_tick" if step else "_no_tick"
            counter[key] += 1
        if "bank" in header:
            counter["bank_switches"] += int(a["bank"] != b["bank"])
        if "spriteHash" in header:
            counter["sprite_changes"] += int(a["spriteHash"] != b["spriteHash"])
        if delta:
            counter["requests_to_show"] += 1
        else:
            request = "request" if int(a["req"]) else "no_request"
            tick = "tick" if int(b["tick"]) > int(a["tick"]) else "no_tick"
            counter["repeat_" + request + "_" + tick] += 1
        if modes[f] != modes[f+1]:
            switches.append({"field": f+1, "from": mode})
    return {"start": int(data[0]["field"]), "modes": counts, "switches": switches}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("routes", nargs="+", type=Path)
    args = parser.parse_args()
    for route in args.routes:
        with (route / "timed.tsv").open() as t, (route / "cad242.tsv").open() as c:
            print(json.dumps({"route": route.name, **summarize(t, c)}))
