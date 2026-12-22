"""Check completed normal fights on a 45-sample Ymir ladder trace.

Bot indices count observed counter changes. HP comes from the last sample
before the exit. Count emitted commands only, never guest acceptance.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

import ladder_controls as controls
from ladder_progress import HEADER

COLUMNS = HEADER[:-1] + ["teamB", "pad"]


def attempts(pads, state, rows, edges):
    by_field = {}
    previous = 0
    for row in rows:
        if len(row) != len(COLUMNS) or row[0] <= previous:
            raise ValueError("invalid ladder order or width")
        previous = row[0]
        if previous <= pads[-1][0]:
            by_field[previous] = row
    for field, gf, raw in pads:
        row = by_field.get(field)
        if row and (row[1], row[-1]) != (gf, raw):
            raise ValueError("wrong ladder counter or pad")
    if by_field.keys() - {p[0] for p in pads}:
        raise ValueError("unmatched ladder field")

    result = []
    start = team = sample = None
    mode = last = -1
    for line in state:
        parts = line.split()
        index = int(parts[0])
        if index > len(pads):
            break
        if not 1 <= index or index < last:
            raise ValueError("bad state index")
        last = index
        field = pads[index-1][0]
        if parts[1] == "MODE":
            old, new = int(parts[2]), int(parts[4])
            won = int(parts[5].removeprefix("won="))
            row = by_field.get(field)
            if old != mode or not row or row[2:4] != [new, won]:
                raise ValueError("unmatched mode")
            mode = new
            if new == 8:
                if old != 4:
                    raise ValueError("wrong entry mode")
                start, entry, team, sample = index, row, None, None
            if old != 8:
                continue
            if team is None or new not in (12, 28):
                raise ValueError("invalid fight exit")
            if entry[3] == 7:
                # Boss forms use different HP semantics.
                continue
            if sample is None or index - sample > 45:
                raise ValueError("missing recent HP")
            if (row[4] != entry[4] or row[9] != entry[9] or row[5:8] != hp[:3]
                    or won - entry[3] not in (0, 1) or new != 12):
                raise ValueError("exit disagrees with last sample or entry")
            counts = Counter((b & 0x3f00, c-a)
                             for (a, b), (c, _) in zip(edges, edges[1:])
                             if start <= a < c <= index)
            result.append(dict(first=entry[0], last=field, stage=entry[4],
                               wins_before=entry[3], awarded=won-entry[3],
                               p1=team[::2], p2=team[1::2], hp=hp,
                               kick4=counts[4096, 4], partner4=counts[4608, 4],
                               tag5=counts[9216, 5]))
        elif parts[1] == "FIGHT":
            if mode != 8 or start != index or team is not None:
                raise ValueError("misplaced fight")
            team = list(map(int, parts[3].removeprefix("chars=").split(",")))
            if (len(team) != 4 or any(not 0 <= x <= 255 for x in team)
                    or (team[1] << 16 | team[3]) != entry[9]
                    or parts[2] != f"stage={entry[4]}" or parts[4] != f"won={entry[3]}"):
                raise ValueError("team, stage or wins mismatch")
        elif parts[1] == "S":
            if parts[2] != f"mode={mode}":
                raise ValueError("sample in wrong mode")
            if mode == 8 and entry[3] < 7:
                hp = [int(x, 16) for x in parts[-1].removeprefix("H=").split("/")]
                if (not parts[-1].startswith("H=") or len(hp) != 4
                        or any(not 0 <= x <= 144 for x in hp) or index % 45):
                    raise ValueError("invalid HP sample")
                sample = index
    return result


def read(folder):
    audit = controls.report(folder)
    bound = audit["checked"]

    def lines(name):
        raw = (folder / name).read_bytes()
        if audit["closed"] and not raw.endswith(b"\n"):
            raise ValueError("partial " + name)
        return raw[:raw.rfind(b"\n")+1].decode().splitlines()

    with (folder / "pads.bin").open("rb") as f:
        pads = list(struct.iter_unpack("<III", f.read(12 * bound)))
    if len(pads) != bound or pads[-1][0] != audit["through_field"]:
        raise ValueError("changed trace")
    header, *rows = lines("ladder.tsv")
    if header.split() != COLUMNS:
        raise ValueError("unexpected ladder columns")
    edges = [tuple(map(int, row.split())) for row in lines("route.txt")]
    fights = attempts(pads, lines("state.txt"), [list(map(int, r.split())) for r in rows], edges)
    return pads, fights


def first_change(stock, partner):
    for index, (a, b) in enumerate(zip(stock, partner), 1):
        if a == b:
            continue
        if a[:2] != b[:2] or a[2] != controls.map_p1(4096, False) or b[2] != controls.map_p1(4608, False):
            raise ValueError(f"unexpected first change at {index}")
        return dict(index=index, field=a[0], gf=a[1])
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--partner", type=Path)
    args = parser.parse_args()
    control, matches = read(args.folder)
    report = dict(checked=len(control), completed_normal=matches)
    if args.partner:
        pads, fights = read(args.partner)
        report.update(first_change=first_change(control, pads), partner_checked=len(pads),
                      partner_completed_normal=fights)
    print(json.dumps(report))
