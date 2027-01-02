"""Audit M16 sound request indices at the master enqueue instruction."""
import argparse
import json
from pathlib import Path

from compare import require

EMPTY = 65535


def append_index(queue, first):
    """Keep requests already waiting ahead of a new arrival if there is room."""
    require(len(queue) == 8 and 0 <= first < 8 and queue[first] == EMPTY,
            "No available request slot")
    tail = max((i + 1 for i, value in enumerate(queue) if value != EMPTY), default=0)
    return tail if first < tail < 8 else first


def audit(data, enabled):
    changes = []
    blocked = 0
    previous = (0, 0)
    count = 0
    for line in data.splitlines():
        row = list(map(int, line.split()))
        require(len(row) == 13, "Malformed insertion")
        field, step, clip, first = row[:4]
        queue = row[4:12]
        require((field, step) >= previous and field >= 1 and step >= 1, "Out of order")
        previous = field, step
        require(all(0 <= q <= EMPTY for q in queue) and 0 <= clip < EMPTY and clip not in queue,
                "Invalid or duplicate request")
        # The slave can clear an earlier slot after the master scans it.
        preferred = append_index(queue, first)
        require(row[-1] == (preferred if enabled else first), "Unexpected slot")
        waiting = [q for q in queue[first+1:] if q != EMPTY]
        if preferred != first:
            changes.append(dict(field=field, step=step, clip=clip, first=first,
                                preferred=preferred, older=waiting))
        elif waiting:
            blocked += 1
        count += 1
    require(count, "Empty log")
    return dict(insertions=count, changes=changes, blocked=blocked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    print(json.dumps(audit(args.log.read_bytes(), not args.control), indent=2))
