"""Account for MVC1075 automatic cadence and the least active 60 fields.

A game flip asks the scheduler for work. It is distinct from a display
bank switch. Balance counts over the whole trace, as a callback may see
a flip before the corresponding cadence decision or slave handoff.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from draw_stages import loader_calls
from field_gaps import active_rows, metric, pending
from pacing_screen import PIPELINE, align_pipeline, pipeline_screen


def balance(rows, samples):
    if len(rows) != len(samples) or len(rows) < 2:
        raise ValueError("missing samples")
    first, last = samples[0], samples[-1]
    if any(s["force"] for s in samples):
        raise ValueError("forced cadence")
    # vb_mode counts decisions since the last switch. An up-switch
    # precedes the vote on that flip. A down-switch follows it.
    origin = first["flips"] - first["vb"]
    partial = 0
    for a, b in zip(samples, samples[1:]):
        if b["field"] != a["field"] + 1 or b["vb"] >= 65535:
            raise ValueError("invalid vote clock")
        up, down = b["to60"] - a["to60"], b["to30"] - a["to30"]
        if (up, down) != (int(a["mode"] > b["mode"]), int(a["mode"] < b["mode"])):
            raise ValueError("mode counter mismatch")
        if up or down:
            if b["flips"] != a["flips"] + 1 or b["vb"] != up:
                raise ValueError("ambiguous switch")
            origin = b["flips"] - b["vb"]
        lag = b["flips"] - b["vb"] - origin
        if lag not in (0, 1) or (b is last and lag):
            raise ValueError("unresolved decision")
        partial += lag
    def delta(key):
        return last[key] - first[key]
    no_flip = Counter(pending(r) for r, a, b in zip(rows, samples, samples[1:])
                      if a["flips"] == b["flips"])
    extra = sum(max(0, b["flips"] - a["flips"] - 1) for a, b in zip(samples, samples[1:]))
    busy = delta("miss30") + delta("miss60")
    hands = delta("hands30") + delta("hands60")
    gated = delta("flips") - busy - hands
    if (gated < 0 or hands != delta("handed") or
            any(s["hands30"] + s["hands60"] != s["handed"] for s in (first, last))):
        raise ValueError("incomplete or impossible handoff counts")
    repeats = changes = 0
    for a, b in zip(rows, rows[1:]):
        flipped = a["bank"] != b["bank"]
        changed = a["spriteHash"] != b["spriteHash"]
        if changed and not flipped:
            raise ValueError("same-bank write requires separate review")
        changes += changed
        repeats += flipped and not changed
    return dict(fields=len(rows)-1, no_flip=sum(no_flip.values()), pending=dict(no_flip),
                extra_flips=extra, mid_vote=partial, gated=gated, busy=busy,
                hand_minus_switch=hands-repeats-changes, repeated=repeats, changed=changes)


def trough(rows, loader):
    seconds = (rows[-1]["pcm_frames"] - rows[0]["pcm_frames"]) / 44100
    if seconds <= 0 or len(rows) < 61:
        raise ValueError("short trace or missing clock")
    worst = metric(rows, "spriteHash", seconds)
    start = worst["min60_start"]
    i = start - rows[0]["field"]
    window = rows[i:i+61]
    lines = Counter()
    for a, b, owner, op in loader_calls(loader, start, start+60):
        duration = min(b, (start+60)*263) - max(a, start*263)
        if duration < 0:
            raise ValueError("bad overlap")
        lines[f"{owner}/{op}"] += duration
    if sum(lines.values()) > 60*263:
        raise ValueError("overlapping driver calls")
    return dict(first=start, changed=worst["min60"],
                ticks=window[-1]["tick"]-window[0]["tick"],
                raw=window[-1]["gf"]-window[0]["gf"],
                fill_pending=sum(pending(r) == "fill" for r in window[:-1]),
                driver_lines=dict(lines), outside_calls=60*263-sum(lines.values()))


def report(folder, fields=1500):
    def lines(name):
        return (folder / (name + ".tsv")).read_text().splitlines()
    timed = lines("timed")
    rows = active_rows(timed, fields)
    raw = list(align_pipeline(timed, lines("pipeline"), rows[0]["field"]))
    pipeline_screen(rows, raw, recovery=True)
    samples = [dict(zip(PIPELINE, map(int, line.split()), strict=True)) for line in raw]
    return dict(case=folder.name, balance=balance(rows, samples),
                trough=trough(rows, lines("loader636")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    for folder in parser.parse_args().folders:
        print(json.dumps(report(folder)))
