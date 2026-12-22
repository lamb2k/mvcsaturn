"""Compare captured object references with loaded graphics regions.

Use the exact candidate's mapping of code to holding region IDs. A stage file
on disc is insufficient. A sampled resident region is necessary but cannot
prove the draw happened, the correct palette was used or pixels were visible.
"""
from object_tiles import objects, tiles


def residency(lines):
    states = {}
    previous = None
    for line in lines:
        row = line.split()
        if len(row) != 31:
            raise ValueError("invalid service row")
        field = int(row[0])
        if previous is not None and field != previous + 1:
            raise ValueError("discontinuous service trace")
        previous = field
        ready = set()
        for slot in row[13:23]:
            state, region = map(int, slot.split(":"))
            if state not in (0, 1, 2) or region < 0:
                raise ValueError("invalid slot")
            if state == 2:
                ready.add(region)
        states[field] = frozenset(ready)
    return states


def inspect(banks, states, holders):
    if not holders or any(not 0 <= k < 0x40000 for k in holders):
        raise ValueError("expected tile codes")
    results = {k: dict(references=0, uncovered=0, first=None) for k in holders}
    for field, gf, data in banks:
        if field not in states:
            raise ValueError("bank outside service trace")
        for key, (x, y, _, _) in tiles(data):
            if key not in holders or not (-16 < x < 352 and -16 < y < 224):
                continue
            row = results[key]
            row["references"] += 1
            if states[field].isdisjoint(holders[key]):
                row["uncovered"] += 1
                if row["first"] is None:
                    row["first"] = (field, gf)
    return results


def load(path, holders):
    with (path / "service.tsv").open() as stream:
        states = residency(stream)
    with (path / "flip266.tsv").open() as stream:
        return inspect(objects((path / "objects292.bin").read_bytes(), stream), states, holders)
