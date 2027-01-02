"""Inspect queued effect requests and slave service opportunities in an M16 trace."""
import argparse
import json
from pathlib import Path

from compare import require, step_records
from effect_delays import effects
from effect_queue import EMPTY

REQUEST = 0x060A5A78
DEMAND = 0x0028E844
CANCEL = 0xFFFFFFFF


def events(data):
    last = 0
    for line in data.splitlines():
        parts = line.split()
        require(len(parts) == 33, "Bad phase record")
        cpu, row = parts[0], list(map(int, parts[1:]))
        field, count, pc = row[:3]
        require(field >= last, "Unordered events")
        last = field
        if pc not in (REQUEST, DEMAND):
            continue
        queue = row[24:]
        require(cpu == (b"M" if pc == REQUEST else b"S") and
                all(0 <= v <= EMPTY for v in queue), "Invalid queue snapshot")
        yield field, count, pc, row[6], row[7], queue, row[22], row[23]


def inspect_wait(data, clip, first, end):
    """Bound by fields, so events in the same refresh may precede the first check."""
    services = []
    positions = set()
    cancelled = []
    for field, count, pc, wanted, age, queue, partial, sectors in events(data):
        if not first <= field <= end:
            continue
        if pc == REQUEST and wanted == clip and age == CANCEL:
            cancelled.append(field)
        if clip not in queue:
            continue
        index = queue.index(clip)
        positions.add(index)
        if pc == DEMAND:
            ahead = [c for c in queue[:index] if c != EMPTY]
            services.append(dict(field=field, step=count - 1, slot=index,
                                 lower_slots=ahead, resuming=partial if sectors else None))
    return dict(slots=sorted(positions), cancellations=cancelled, service_entries=services)


def report(read, last, clip, occurrence):
    fields, _ = step_records(read("step.tsv"), last)
    items = effects(read, last)
    match = [e for e in items if (e["clip"], e["occurrence"]) == (clip, occurrence)]
    require(len(match) == 1, "Unknown sound occurrence")
    event = match[0]
    # Different requests for the same sound can share a pending load. Keep
    # timing specific to the selected voice and queue observations per clip.
    rows = [list(map(int, line.split()[1:9])) for line in read("voices.tsv").splitlines()
            if line.split()[0] == b"Q"]
    keys = {(c, due, born) for f, _, _, c, due, born, now, _ in rows
            if c == clip and f == event["checked_at"] and born == event["born"]
            and now - due == event["first_check"]}
    require(len(keys) == 1, "Ambiguous voice")
    checks = [r for r in rows if (r[3], r[4], r[5]) in keys and fields[5] <= r[0] < fields[4000]]
    require(checks and checks[0][0] == event["checked_at"], "Missing voice checks")
    final = checks[-1]
    return dict(event=event, checks=len(checks), last_check=final[0], last_age=final[6]-final[4],
                queue=inspect_wait(read("phase.tsv"), clip, event["checked_at"],
                                   event.get("started_at", final[0])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("clip", type=int)
    parser.add_argument("occurrence", type=int)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.recording / f).read_bytes(), args.last,
                            args.clip, args.occurrence), indent=2))
