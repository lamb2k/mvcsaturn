"""Check immediate rereads using the 24-slot fill277 probe at fl_iox entry."""
import argparse
from collections import Counter
import json
from pathlib import Path


def audit(lines, completed):
    rows = [tuple(map(int, line.split())) for line in lines]
    if not rows or len(rows) != completed:
        raise ValueError("trace and completed fill count disagree")
    for row in rows:
        if len(row) != 33:
            raise ValueError("expected nine fields and 24 owners")
        _, _, page, g, slot, size, limit, nxt, _, *owners = row
        if (limit != 24 or size not in (1024, 2048, 4096) or g % 16
                or not 0 <= g <= 64-size//64 or not 0 <= page < 1024
                or not 0 <= slot <= limit-size//1024 or not 0 <= nxt < limit
                or any(o != 65535 and (not 0 <= o < 65535 or o % 16) for o in owners)):
            raise ValueError("unexpected fill layout")
    events = []
    for prior, write, following in zip(rows, rows[1:], rows[2:]):
        if not prior[0] <= write[0] <= following[0]:
            raise ValueError("reversed fields")
        # fl_iox runs after clearing the victims. Recover their identities
        # from the preceding probe only for disjoint destination slots.
        for slot in range(write[4], write[4]+write[5]//1024):
            if prior[4] <= slot < prior[4]+prior[5]//1024:
                continue
            key = prior[9+slot]
            if key == 65535 or key in write[9:] or key in following[9:]:
                continue
            if prior[9:].count(key) != 1 or write[9+slot] != 65535:
                continue
            start = following[2]*64 + following[3]
            if start <= key < start + following[5]//64:
                events.append(dict(field=write[0], next_field=following[0], slot=slot,
                                   key=key//16, next_bytes=following[5]))
    return dict(calls=len(rows), immediate_runs=events,
                by_size=dict(Counter(e["next_bytes"] for e in events)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", type=Path)
    p = parser.parse_args().route
    data = (p/"timed.tsv").read_text().splitlines()
    if len(data) < 902:
        raise ValueError("incomplete timed window")
    col = data[0].split().index("fills")
    completed = int(data[-1].split()[col])-int(data[-901].split()[col])
    with (p/"fill277.tsv").open() as stream:
        print(json.dumps(audit(stream, completed)))
