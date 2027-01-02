"""Find packed data transfers inside synchronous fill requests on a stock M16 image."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import LOAD, RECORD, picture_changes, require, step_records
from drive_overlap import commands, directory
from holds import packed_reads


def answer_windows(raw, lines, start):
    """The recorder logs fill_poll answers, excluding the separate 4160-byte path."""
    answers = []
    last = 0
    for line in lines:
        p = line.split()
        require(len(p) >= 6 and p[5] == b"same", "Unverified fill answer")
        first, end, key, offset, length = map(int, p[:5])
        require(last <= first <= end, "Invalid fill window")
        if first >= start:
            require(0 <= key < 3840 and 0 <= offset < 2048 and
                    (0 < length <= 2048 - offset or
                     (offset == 0 and length == 4096 and key + 1 < 3840)), "Invalid fight fill")
            answers.append((first, end, key, offset, length))
        last = end
    require(len(raw) % (2 * RECORD) == 0, "Partial cache call")
    by_miss = {}
    i = 0
    for pos in range(0, len(raw), 2 * RECORD):
        _, field, step, op, key, offset, size = struct.unpack_from(">7I", raw, pos)
        if op != LOAD or size == 4160:
            continue
        require(i < len(answers), "Missing fill answer")
        first, end, *request = answers[i]
        require(request == [key, offset, size] and first <= field <= end, "Mismatched fill answer")
        hit, = struct.unpack_from(">I", raw, pos + RECORD + 32)
        if not hit and offset + size <= 2048:
            index = (field, step - 1, key)
            require(index not in by_miss, "Ambiguous miss")
            by_miss[index] = first, end
        i += 1
    require(i == len(answers), "Unexpected extra fill answer")
    return by_miss


def match(calls, windows, drive, gaps, begin, end):
    require(len(calls) == len(drive), "Different packed transfer counts")
    available = windows.copy()
    rows = []
    for call, (first, last, sector, kind) in zip(calls, drive):
        index = call["lookup"], call["update"], call["key"]
        require(index in available and sector == call["sector"], "Unpaired packed miss")
        start, stop = available.pop(index)
        require(start <= call["lookup"] <= first <= last <= call["done"] <= stop,
                "Command outside synchronous fill")
        if begin <= start < end:
            held = sum(max(0, min(last, b, end) - max(first, a)) for a, b in gaps)
            rows.append(dict(sector=sector, update=call["update"], key=call["key"],
                             kind=kind, wait=min(stop, end) - start,
                             drive=max(0, min(last, end) - first), held=held))
    return rows


def measure(read, lines, files):
    steps = read("step.tsv")
    last = len(steps.splitlines()) - 2
    require(last in (3600, 4000, 4100), "Unexpected recording length")
    fields, _ = step_records(steps, last)
    begin, end = fields[5], fields[min(last, 4000)]
    visible = picture_changes(read("visible.bin"), begin, end)
    gaps = [(a, b) for a, b in zip(visible, visible[1:]) if b - a >= 30]
    raw = read("ranks.bin")
    calls = packed_reads(raw, read("ldchk.tsv"), fields[0], end)
    windows = answer_windows(raw, read("answers.tsv").splitlines(), fields[0])
    extents = [(a, b) for a, b, name in files if name == "ROMD.BIN"]
    require(len(extents) == 1, "Missing unique data file")
    base, limit = extents[0]
    drive = []
    for first, stop, kind, (fad, count) in commands(lines, files, fields[0] - 60):
        if base + 3840 <= fad < limit and first >= fields[0]:
            require(count == 4 and kind in ("first_data", "repeat_data"),
                    "Expected four completed sectors")
            drive.append((first, stop, fad - base, kind))
    return match(calls, windows, drive, gaps, begin, end)


def choose(histories, count=32, minimum=3):
    require(0 < minimum <= len(histories) and count > 0, "Bad selection limits")
    votes, scores = Counter(), Counter()
    for rows in histories:
        votes.update({row["sector"] for row in rows})
        for row in rows:
            scores[row["sector"]] += row["drive"] + row["held"]
    eligible = [k for k, n in votes.items() if n >= minimum]
    return sorted(sorted(eligible, key=lambda k: (-scores[k], k))[:count])


def summarize(rows):
    return dict(requests=len(rows), **{key: sum(row[key] for row in rows)
                                      for key in ("wait", "drive", "held")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--train", nargs=2, type=Path, action="append", required=True)
    parser.add_argument("--check", nargs=2, type=Path, action="append", default=[])
    parser.add_argument("--count", type=int, default=32)
    parser.add_argument("--minimum", type=int, default=3)
    args = parser.parse_args()
    with args.image.open("rb") as iso:
        files = directory(iso)
    histories, paths, logs = [], set(), set()
    for folder, log in args.train + args.check:
        require(folder.resolve() not in paths and log.resolve() not in logs, "Repeated recording")
        paths.add(folder.resolve())
        logs.add(log.resolve())
        with log.open(encoding="ascii") as drive:
            histories.append(measure(lambda name: (folder / name).read_bytes(), drive, files))
    chosen = choose(histories[:len(args.train)], args.count, args.minimum)
    print(json.dumps(dict(sectors=chosen, runs=[
        dict(all=summarize(rows), selected=summarize([r for r in rows if r["sector"] in chosen]),
             first=summarize([r for r in rows if r["kind"] == "first_data"]))
        for rows in histories]), indent=2))
