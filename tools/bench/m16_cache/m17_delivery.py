"""Audit M17 native selection and read results in the private Trial 4 harness."""
import argparse
import json
from pathlib import Path

from compare import GAME, RECORD, require, step_records
from evictions import entries
from match_prediction import expanded
from match_stalls import scope
from roster_plan import OPENING, identity, select
from stage_transfer import report as stage_report


def decision(ram, record):
    """Only opening_run has an installed image in this experiment."""
    _, _, stage = identity(ram)
    require(stage == 3, "No stage 3 hook expected")
    installed = select(ram) == OPENING
    start, stop, view, end, top, opponents, base, tail = map(int, record.split())
    require(0 < start < stop and opponents == int.from_bytes(ram[0x40b4:0x40b8], "big")
            and base == 0x027f9000 and 0 <= tail <= 24, "Invalid driver window")
    expected = (2, 938, 274432) if installed else (0, 896, 252160)
    require((view, end, top) == expected, "Wrong disc view, sector or high water mark")
    return start, stop, installed


def reuse(raw, drive, entry, begin, end):
    """A verified cache hit can cross a field boundary. Check the actual range and bus."""
    require(raw and len(raw) % (2*RECORD) == 0 and entry < begin <= end,
            "Invalid fallback interval")
    seen = []
    for offset in range(0, len(raw), RECORD):
        field = int.from_bytes(raw[offset+4:offset+8], "big")
        if entry <= field <= end:
            require(entries(raw, offset).get(1089) == (0x33dc, 0x33df),
                    "Adjacent cache tag was lost or replaced")
            seen.append(field)
    require(seen and seen[0] == entry and seen[-2:] == [begin, end],
            "Missing before/after cache snapshots")
    spans = [(int(row[0]), int(row[14])) for row in map(str.split, drive)]
    require(spans and spans[0][0] < begin and spans[-1][1] > end and
            all(b < begin or a > end for a, b in spans), "Drive active during reuse")
    return dict(begin=begin, end=end, snapshots=len(seen))


def program_events(trace, disc, fields, enabled):
    """Audit the one-shot guest hook against the observed read completions."""
    rows = [line.split() for line in trace.splitlines()]
    names = [b"direct", b"resident", b"request"]
    if enabled:
        names.append(b"decoded")
    names.append(b"returned")
    require(all(len(r) == 6 for r in rows) and [r[0] for r in rows] == names,
            "Incomplete program transfer")
    clocks = [int(r[1]) for r in rows]
    require(clocks == sorted(clocks) and
            fields[0] <= clocks[0] <= clocks[1] < fields[1] and
            fields[15] <= clocks[2] <= clocks[-1] <= fields[16] and
            all(int(r[2]) == (1 if i < 2 else 16) and int(r[3]) == int(enabled)
                for i, r in enumerate(rows)), "Incorrect episode or control")
    require(int(rows[2][4]) == 0x0600fdbc and int(rows[-1][4]) == int(enabled)
            and rows[2][5] == rows[-1][5], "Invalid call or return")
    block, overlay = [], []
    for line in disc.splitlines():
        row = line.split()
        if not fields[0] <= int(row[0]) < fields[-1] or row[2] != b"read":
            continue
        if row[3] == b"ROMD.BIN":
            target, start = block, 5412
        elif row[3] == b"OVL.BIN":
            target, start = overlay, 499
        else:
            continue
        sector, count = map(int, row[4:6])
        if sector < start + 4 and sector + count > start:
            require((sector, count) == (start, 4) and row[6:8] == [b"8192", b"same"]
                    and len(row) == 9, "Unexpected program or carrier read")
            target.append((int(row[0]), row[8]))
    require(len(block) == 1 and clocks[0] <= block[0][0] <= clocks[1] and
            len(overlay) == int(not enabled) and
            (enabled or clocks[-1] <= overlay[0][0] <= fields[16]),
            "Unexpected disc activity for program 58")
    return dict(block=block[0][1].decode("ascii"), arrived=block[0][0],
                request=clocks[2], returned=clocks[-1], next_update=fields[16],
                delivered=None if enabled else overlay[0][0])


def program_pair(control, trial, origin):
    evidence = []
    for enabled, read in enumerate((control, trial)):
        scoped = scope(read, origin)[0]
        fields, _ = step_records(scoped("step.tsv"), 4000)
        evidence.append(program_events(scoped("pg237.tsv"), scoped("ldchk.tsv"), fields, enabled))
    left, right = evidence
    require(all(left[k] == right[k] for k in ("block", "arrived", "request")),
            "Unequal carrier or request timing")
    return dict(control=left, trial=right,
                fields_saved=left["next_update"] - right["next_update"])


def report(control, trial, origin, drive):
    before, after = [scope(read, origin)[0] for read in (control, trial)]
    ram = after("ram0.bin")
    require(before("ram0.bin") == ram, "Different opening state")
    start, stop, installed = decision(ram, after("bank17.tsv"))
    left, a = step_records(before("step.tsv"), 4000)
    fields, b = step_records(after("step.tsv"), 4000)
    require(left[0] == fields[0] <= start < stop < fields[1] and
            all(x[k] == y[k] for x, y in zip(a, b, strict=True) for k in GAME),
            "Unmatched fight or stage window")
    rows = [line.split() for line in after("ldchk.tsv").splitlines()
            if start <= int(line.split()[0]) <= stop]
    if installed:
        detail = stage_report(after, drive, layout="stage_pin")
        require((detail["start"], detail["returned"]) == (start, stop),
                "Wrong selected transfer window")
    else:
        require(len(rows) == 1 and rows[0][1:] == [
            b"S", b"read", b"ROMG.BIN", b"880", b"16", b"32768", b"same", b"d4cc290ff0356fcd"],
            "Expected original stage only")
        detail = None
    verified = []
    for line in after("answers.tsv").splitlines():
        row = line.split()
        if stop < int(row[0]) < fields[-1]:
            require(row[5] == b"same", "Incorrect data response")
            if not installed and row[2:5] == [b"1089", b"1024", b"1024"]:
                verified.append(reuse(after("ranks.bin"), drive, start, int(row[0]), int(row[1])))
    if not installed and origin == 65000:
        require(verified, "Stock recording did not reuse the block beside the stage")
    return dict(match=identity(ram), origin=origin, installed=installed, start=start, stop=stop,
                stage_reads=len(rows), reused_1089=verified, delivery=detail,
                identical_fields=left == fields)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("drive", type=Path)
    parser.add_argument("origin", type=int, choices=(39600, 65000))
    parser.add_argument("--program", action="store_true", help="Check disabled vs enabled program 58")
    args = parser.parse_args()
    control, trial = expanded(args.control), expanded(args.trial)
    result = report(control, trial, args.origin, args.drive.read_text(encoding="ascii").splitlines())
    if args.program:
        result["program"] = program_pair(control, trial, args.origin)
    print(json.dumps(result, indent=2))
