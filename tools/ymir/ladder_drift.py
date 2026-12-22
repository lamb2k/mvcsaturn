"""Explain a strict replay mismatch. No guest consumption or branch verdict."""
import argparse
import json
from itertools import zip_longest
from pathlib import Path

import ladder_boss
import ladder_controls
import ladder_replay


def differences(old, new, stop, reference, trial):
    if not old or not new or not old[-1][0] < stop <= new[-1][0]:
        raise ValueError("need a fatal control and candidate reaching the stop")
    spans = ladder_controls.held_differences(old, new, stop)
    result = {"first_held_difference": spans[0] if spans else None,
              "different_fields": sum(b-a for a, b, *_ in spans)}
    for key, columns in (("sample_clock", slice(0, 2)), ("sample_word", slice(2, 3))):
        result[key] = None
        for i, (a, b) in enumerate(zip_longest(old, (r for r in new if r[0] < stop)), 1):
            if a is None or b is None or a[columns] != b[columns]:
                result[key] = dict(index=i, reference=a, candidate=b)
                break
    result["entries"] = []
    for run in (reference, trial):
        if not run["fights"] or not run["candidates"]:
            raise ValueError("missing opponent evidence")
    for i, (a, b) in enumerate(zip_longest(*(r["fights"] for r in (reference, trial))), 1):
        if a is None:
            break
        keys = ("wins", "stage", "p1", "p2", "field", "counter", "sample")
        changed = [k for k in keys if a[k] != b[k]] if b else ["missing"]
        result["entries"].append(dict(attempt=i, changed=changed, reference=a, candidate=b))
    result["schedule_rows"] = [reference["candidates"], trial["candidates"]]
    result["common_rows"] = sorted(set(reference["candidates"]) & set(trial["candidates"]))
    return result


def at_stop(capture, fights, stop):
    """Use the last sampled mode through stop. Never borrow a later entry."""
    pads, samples, _ = capture
    if not pads or pads[-1][0] < stop:
        raise ValueError("stop not reached")
    row = next((r for r in reversed(samples) if r[0] <= stop), None)
    if row is None:
        raise ValueError("no sample before stop")
    result = dict(sample_field=row[0], mode=row[2], wins=row[3], stage=row[4])
    if row[2] == 8:
        i = next((i for i in reversed(range(len(fights))) if fights[i]["field"] <= row[0]), None)
        if i is None:
            raise ValueError("no fight entry before stop")
        result.update(attempt=i+1, entry=fights[i])
    return result


def report(reference, trial, program):
    strict = ladder_replay.report(reference, trial)
    if not ladder_controls.report(trial)["closed"]:
        raise ValueError("need a closed candidate")
    runs = [ladder_boss.opponent_report(path, program) for path in (reference, trial)]
    old, new = (ladder_replay.capture(path) for path in (reference, trial))
    return dict(strict=strict, candidate_at_stop=at_stop(new, runs[1]["fights"], strict["stop"]),
                diagnostic=differences(old[0], new[0], strict["stop"], *runs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "trial", "program"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.reference, args.trial, args.program)))
