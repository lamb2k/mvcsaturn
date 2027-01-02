"""Check which neighbours could be lost by serving each selected packed row once."""
import argparse
from collections import Counter
import json
from pathlib import Path

from compare import require
from lookahead import recording


def exposure(events, targets):
    # Count the first demand after each skipped offer, until an independent
    # offer appears. This does not model actual residency or survival.
    skipped, pending, risk = set(), set(), Counter()
    for _, key, sectors in events:
        if key is None:
            for sector in sectors:
                if sector in pending:
                    pending.remove(sector)
                    risk[sector] += 1
        elif key in targets and key not in skipped:
            skipped.add(key)
            for sector in sectors:
                if sector not in targets:
                    pending.add(sector)
        else:
            for sector in (*sectors, key):
                pending.discard(sector)
    return skipped, risk


def keys(filename):
    lines = Path(__file__).with_name(filename).read_text().splitlines()
    rows = [list(map(int, line.split())) for line in lines if line.strip() and not line.startswith("#")]
    values = [k for row in rows for k in row]
    require(len(values) == len(set(values)) and all(0 <= k < 3840 for k in values),
            "Bad sector list")
    return set(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="+", type=Path)
    args = parser.parse_args()
    targets = keys("first_use.txt")
    extended = keys("first_use_neighbours.txt")
    require(targets <= extended, "Missing primary sector")
    runs, neighbours = [], set()
    for folder in args.recordings:
        events = []
        recording(lambda name: (folder / name).read_bytes(), events=events)
        skipped, risk = exposure(events, targets)
        runs.append(dict(packed_rows=len(skipped), requests=sum(risk.values()),
                         sectors=sorted(risk)))
        neighbours.update(risk)
    print(json.dumps(dict(runs=runs, neighbours=sorted(neighbours),
                          outside_list=sorted(neighbours - extended)), indent=2))
