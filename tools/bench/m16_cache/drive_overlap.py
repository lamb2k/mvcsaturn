"""Measure drive activity during long picture holds or game updates in M16 recordings."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import struct

from compare import picture_changes, require, step_records


def directory(iso):
    """Read only the volume descriptor and root directory of a cooked M16 ISO."""
    iso.seek(16 * 2048)
    header = iso.read(2048)
    require(header[:7] == b"\x01CD001\x01", "Expected an ISO with 2048-byte sectors")
    def extent(buf, i):
        block, size = struct.unpack_from("<I4xI", buf, i + 2)
        return block + 150, size

    fad, length = extent(header, 156)
    require(0 < length <= 1024 * 1024, "Unexpected root size")
    iso.seek((fad - 150) * 2048)
    root = iso.read(length)
    require(len(root) == length, "Truncated directory")
    result = []
    i = 0
    while i < length:
        n = root[i]
        if not n:
            i = (i // 2048 + 1) * 2048
            continue
        require(n >= 34 and i + n <= length and root[i+32] <= n - 33, "Bad directory record")
        if not root[i+25] & 2:
            start, size = extent(root, i)
            name = root[i+33:i+33+root[i+32]].split(b";")[0].decode("ascii")
            result.append((start, start + (size + 2047) // 2048, name))
        i += n
    require({"ROMD.BIN", "OVL.BIN"} <= {name for _, _, name in result}, "Missing M16 files")
    return result


def commands(lines, files, warmup):
    seen = set()
    previous = 0
    for line in lines:
        row = line.split()
        require(len(row) == 17 and row[15] in ("done", "cut"), "Bad drive log")
        first, fad, count, last = (int(row[i]) for i in (0, 5, 6, 14))
        require(previous <= first <= last and count > 0, "Invalid or overlapping drive command")
        previous = last
        require(int(row[7]) == sum(int(row[i]) for i in (8, 9, 10, 12)), "Bad drive tick total")
        key = fad, count
        if first < warmup:
            if row[15] == "done":
                seen.add(key)
            continue
        matches = [name for a, b, name in files if a <= fad and fad + count <= b]
        require(len(matches) == 1, "Command outside a unique file extent")
        name = matches[0]
        kind = ("data" if name == "ROMD.BIN" else "program" if name == "OVL.BIN"
                else "music" if name.startswith("MUS") else "effects" if name.startswith("SND")
                else "other_file")
        if row[15] == "cut":
            label = "cut_" + kind
        else:
            label = ("repeat_" if key in seen else "first_") + kind
            seen.add(key)
        yield first, last, label, key


def overlap(changes, intervals):
    """Charge each field at most once. Count only the intersection of [start, end) windows."""
    holds = []
    for left, right in zip(changes, changes[1:]):
        if right - left < 30:
            continue
        counts = Counter()
        for start, end, label, _ in intervals:
            duration = min(end, right) - max(start, left)
            if duration > 0:
                counts[label] += duration
        counts["outside_commands"] = right - left - sum(counts.values())
        require(counts["outside_commands"] >= 0, "Overlapping drive spans")
        holds.append((left, right, counts))
    return holds


def shared_reads(histories):
    """Count first commands overlapping long gaps in at least N recordings."""
    require(histories, "No recordings")
    votes, fields = Counter(), Counter()
    for history in histories:
        votes.update(history.keys())
        fields.update(history)
    result = []
    for minimum in range(len(histories), 0, -1):
        selected = [key for key, count in votes.items() if count >= minimum]
        result.append(dict(minimum=minimum, commands=len(selected),
                           transfer_kib=sum(2 * length for fad, length in selected),
                           fields=sum(fields[key] for key in selected)))
    return result


def data_read_fields(intervals, lo, hi):
    """Count refresh boundaries crossed by complete 8 KiB game-data reads."""
    return Counter(stop - start for start, stop, label, (_, sectors) in intervals
                   if lo <= start <= stop < hi and sectors == 4
                   and label in ("first_data", "repeat_data"))


def report(read, lines, files, last, updates=False, history=None):
    require(last in (3000, 3600, 4000, 4100), "Unexpected trace length")
    fields, _ = step_records(read("step.tsv"), last)
    end = min(last, 4000)
    changes = (fields[5:end+1] if updates else
               picture_changes(read("visible.bin"), fields[5], fields[end]))
    intervals = list(commands(lines, files, fields[0] - 60))
    require(intervals, "No drive history")
    holds = overlap(changes, intervals)
    if history is not None:
        require(not history, "Expected a fresh history")
        for start, stop, label, key in intervals:
            if label in ("first_data", "first_program"):
                span = sum(max(0, min(stop, b) - max(start, a)) for a, b, _ in holds)
                if span:
                    history[key] = span
    totals = Counter()
    for _, _, counts in holds:
        totals.update(counts)
    peak = None
    if holds:
        a, b, counts = max(holds, key=lambda h: h[1] - h[0])
        peak = dict(update=bisect_right(fields, a) - 1, fields=b - a, overlap=counts)
    return dict(metric="update" if updates else "picture", intervals_30=len(holds),
                data_8k_fields=data_read_fields(intervals, fields[5], fields[end]),
                fields_30=sum(totals.values()), overlap=totals, peak=peak)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("drive", type=Path)
    parser.add_argument("iso", type=Path)
    parser.add_argument("--last", type=int, required=True)
    parser.add_argument("--updates", action="store_true", help="Measure update gaps instead of presentations")
    parser.add_argument("--also", action="append", nargs=2, type=Path, metavar=("DIR", "LOG"),
                        help="Additional recording of the same build and length")
    args = parser.parse_args()
    with args.iso.open("rb") as iso:
        files = directory(iso)
    runs, histories, paths = [], [], set()
    for folder, log in [(args.directory, args.drive), *(args.also or [])]:
        require(log.resolve() not in paths, "Duplicate drive recording")
        paths.add(log.resolve())
        histories.append({})
        with log.open(encoding="ascii") as drive:
            runs.append(report(lambda f: (folder / f).read_bytes(), drive, files,
                               args.last, args.updates, histories[-1]))
    common = sorted(set.intersection(*(set(h) for h in histories)))
    reads = []
    for fad, count in common:
        name, offset = next((f, fad - a) for a, b, f in files if a <= fad < b)
        reads.append(dict(file=name, sector=offset, sectors=count,
                          fields=[h[fad, count] for h in histories]))
    print(json.dumps(dict(runs=runs, shared=shared_reads(histories), common=reads), indent=2))
