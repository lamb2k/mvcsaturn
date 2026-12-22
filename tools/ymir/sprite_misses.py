"""Fail on missing sprite artwork in an active MVC258-layout capture."""
import csv
import json
from pathlib import Path
import sys


def inspect(rows, events, *, fields=900):
    active = [r for r in rows if int(r["active"])]
    if fields <= 0 or len(active) != fields + 1:
        raise ValueError(f"expected {fields} fields and a starting sample")
    start = int(active[0]["active"])
    counts = {}
    for i, row in enumerate(active):
        if int(row["field"]) != start+i or int(row["active"]) != start:
            raise ValueError("invalid field sequence")
        counts[start+i] = int(row["tiles"])
    codes = set()
    last = -1
    previous = 0
    first = None
    for line in events:
        f, gf, mode, total, *values = line.split()
        field = int(f)
        if field <= last or int(total) <= previous:
            raise ValueError("unordered miss log or counter reset")
        last, previous = field, int(total)
        if field > start+fields:
            break
        if field >= start and counts[field] != previous:
            raise ValueError("graphics counter mismatch")
        if field >= start and first is None:
            first = field
        codes.update(int(v[8:], 16) for v in values if v.startswith("settled="))
    if previous and last > start+fields:
        raise ValueError("unexpected events beyond active window")
    if previous != counts[start+fields] or len(codes) > previous:
        raise ValueError("incomplete or inconsistent miss log")
    fight = sorted(v & 0xffffff for v in codes if v >> 24 == 8)
    return dict(clean=not previous, total_requests_missing=previous,
                active_increase=previous-counts[start], first_active_event=first,
                distinct_fight_codes=len(fight), saturated=len(codes) >= 2048)


def load(path, *, fields=900):
    with (path / "timed.tsv").open() as t, (path / "missing.tsv").open() as m:
        return inspect(csv.DictReader(t, delimiter=" "), m, fields=fields)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("provide one or more capture directories")
    results = {p: load(Path(p)) for p in sys.argv[1:]}
    print(json.dumps(results, indent=2))
    sys.exit(int(any(not r["clean"] for r in results.values())))
