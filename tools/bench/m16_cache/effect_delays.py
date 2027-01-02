"""Locate changes in effect delays on two matched M16 gameplay recordings."""
import argparse
import json
from pathlib import Path

from compare import compare, require, step_records


def effects(read, last, *, follow_starts=False):
    fields, _ = step_records(read("step.tsv"), last)
    begin, end = fields[5], fields[min(last, 4000)]
    stop = fields[last] if follow_starts else end
    requests = {}
    pending = None
    result = []
    counts = {}
    for line in read("voices.tsv").splitlines():
        row = line.split()
        require(row and row[0] in (b"C", b"Q", b"K"), "Unknown voice event")
        if row[0] == b"C":
            continue
        require(len(row) >= 9, "Short voice event")
        field, step, ptr, clip, due, born, now, address = map(int, row[1:9])
        if not begin <= field < stop:
            continue
        require(now >= due and step > 0, "Invalid voice timing")
        key = clip, due, born
        if row[0] == b"Q":
            require(pending is None, "Missing key-on")
            if key not in requests:
                counts[clip] = counts.get(clip, 0) + 1
                requests[key] = dict(clip=clip, occurrence=counts[clip], born=born,
                                     first_check=now - due, ready=bool(address),
                                     checked_at=field, update=step - 1, delay=None)
                result.append(requests[key])
            event = requests[key]
            require(event["delay"] is None and field >= event["checked_at"] and
                    now - due >= event["first_check"], "Invalid repeated check")
            if address:
                pending = key, ptr, address, field, now
        else:
            require(pending is not None and pending[:3] == (key, ptr, address)
                    and field >= pending[3] and now >= pending[4], "Inconsistent key-on")
            requests[key]["delay"] = now - due
            requests[key]["started_at"] = field
            pending = None
    require(pending is None and result, "Incomplete effect recording")
    return [event for event in result if event["checked_at"] < end]


def changes(before, after):
    require([(e["clip"], e["occurrence"]) for e in before] ==
            [(e["clip"], e["occurrence"]) for e in after], "Different effect requests")
    rows = []
    for a, b in zip(before, after):
        if a["delay"] is None or b["delay"] is None:
            continue
        delta = b["delay"] - a["delay"]
        if delta:
            first = b["first_check"] - a["first_check"]
            rows.append(dict(delta=delta, before_check=first, after_check=delta - first,
                             baseline=a, trial=b))
    return sorted(rows, key=lambda x: -x["delta"])


def report(before, after, last):
    comparison = compare(before, after, last)
    a, b = effects(before, last), effects(after, last)
    for key, events in (("baseline", a), ("trial", b)):
        stats = comparison[key]["sound"]
        delays = [e["delay"] for e in events if e["delay"] is not None]
        late = [n for n in delays if n > 1]
        require(stats == dict(requests=len(events), missing=len(events) - len(delays),
                              late=len(late), late_sum=sum(late)), "Effect count mismatch")
    return dict(lost=comparison["lost_starts"], restored=comparison["restored_starts"],
                changes=changes(a, b))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda n: (args.baseline / n).read_bytes(),
                            lambda n: (args.trial / n).read_bytes(), args.last), indent=2))
