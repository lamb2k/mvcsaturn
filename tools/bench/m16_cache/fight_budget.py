"""Count all drive commands and estimate a sector-granular fight working set."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from compare import requests, require, step_records
from drive_overlap import commands, directory


def category(name):
    for prefix, label in (("ROMD.", "data"), ("OVL.", "program"), ("MUS", "music"),
                          ("SND", "effects"), ("MX", "graphics"), ("ST", "stage"), ("SU", "stage")):
        if name.startswith(prefix):
            return label
    return "other"


def tally(intervals, files, begin, end):
    """Include same-field starts and carry-in. Keep cut requests in the count."""
    counts, cuts, carried = Counter(), Counter(), Counter()
    for start, stop, label, (address, size) in intervals:
        if start >= end or (start < begin and stop <= begin):
            continue
        name, = (n for a, b, n in files if a <= address and address + size <= b)
        key = category(name)
        counts[key] += 1
        if start < begin:
            carried[key] += 1
        if label.startswith("cut_"):
            cuts[key] += 1
    return dict(commands=sum(counts.values()), by_file_type=counts, cuts=cuts, carry_in=carried)


def footprint(raw, files, begin, end, repeats=None):
    """Logical sectors returned to the loader, including repeated access only once."""
    limits = {name: b-a for a, b, name in files}
    unique = defaultdict(set)
    for line in raw.splitlines():
        row = line.split()
        require(len(row) == 9 and row[7] == b"same", "Unverified loader response")
        if not begin <= int(row[0]) < end:
            continue
        name = row[3].decode("ascii")
        offset, length, size = map(int, row[4:7])
        require(name in limits and 0 <= offset < offset + length <= limits[name]
                and 0 < size <= length * 2048, "Invalid file or sector range")
        key = category(name)
        for sector in range(offset, offset+length):
            if repeats is not None and (name, sector) in unique[key]:
                repeats[key] += 1
            unique[key].add((name, sector))
    return unique


def sizes(unique):
    return {key: len(items)*2 for key, items in unique.items()}


def measure(read, log, files, last, start, combined, loads=None):
    require(last in (3600, 4000, 4100) and 0 <= start < min(last, 4000), "Invalid window")
    fields, _ = step_records(read("step.tsv"), last)
    lo, hi = fields[start], fields[min(last, 4000)]
    require(lo < hi, "Empty field interval")
    # Boot includes directory reads outside file extents. Reject an early command
    # that straddles the measurement boundary instead of discarding it unseen.
    warmup = fields[0] - 60
    lines = list(log)
    rows = list(commands(lines, files, warmup))
    require(lines and int(lines[0].split()[0]) < warmup, "Missing drive history")
    require(all(int(r[0]) >= warmup or int(r[14]) <= lo for r in map(str.split, lines)),
            "Command crosses warmup and measurement boundary")
    counts = tally(rows, files, lo, hi)
    if loads is not None:
        loads.extend(key for key, _, timed in requests(read("ranks.bin"), lo, hi) if timed)
    repeats = Counter()
    incoming = footprint(read("ldchk.tsv"), files, lo, hi, repeats)
    for key, entries in incoming.items():
        combined.setdefault(key, set()).update(entries)
    return dict(**counts, loader_kib=sizes(incoming), repeated_sectors=repeats)


def decode(data, size):
    """Validate a stored program-data window independently of the maker."""
    if len(data) == size:
        return data
    out = bytearray()
    cursor = 0
    while cursor < len(data):
        tag = data[cursor]
        cursor += 1
        if tag < 128:
            require(cursor + tag < len(data), "Short literal")
            out.extend(data[cursor:cursor + tag + 1])
            cursor += tag + 1
        else:
            require(cursor < len(data), "Short reference")
            back = (tag & 7)*256 + data[cursor] + 1
            cursor += 1
            count = 3 + ((tag >> 3) & 15)
            if count == 18:
                require(cursor < len(data), "Missing length")
                count += data[cursor]
                cursor += 1
            require(back <= len(out), "Invalid distance")
            for _ in range(count):
                out.append(out[-back])
        require(len(out) <= size, "Long output")
    require(len(out) == size, "Short output")
    return bytes(out)


def compact(loads, romd, pack):
    """Count one lossless interval per logical sector. Never save payloads."""
    spans = {}
    for key, offset, size in loads:
        require(0 <= key < 3840 and 0 <= offset < 2048 and 0 < size <= 4160
                and key*2048 + offset + size <= min(len(romd), 3840*2048), "Invalid data load")
        while size:
            take = min(2048-offset, size)
            lo, hi = spans.get(key, (2048, 0))
            spans[key] = min(lo, offset), max(hi, offset + take)
            key, offset, size = key+1, 0, size-take
    total = 16 + 12*len(spans)
    for key, (lo, hi) in spans.items():
        sector = romd[key*2048:key*2048+2048]
        def encoded(raw):
            payload = pack(raw)
            if len(payload) >= len(raw):
                return len(raw)
            require(decode(payload, len(raw)) == raw, "Data mismatch")
            return len(payload)
        n = encoded(sector[lo:hi])
        if (lo, hi) != (0, 2048):
            n = min(n, encoded(sector))
        total += (n + 3) & ~3
    return dict(requests=len(loads), sectors=len(spans), packed_bytes=total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("--run", nargs=3, required=True, action="append", metavar=("DIR", "LOG", "LAST"))
    parser.add_argument("--start", type=int, default=5)
    parser.add_argument("--compact", action="store_true", help="Also budget all ranks.bin data loads")
    args = parser.parse_args()
    with args.iso.open("rb") as iso:
        files = directory(iso)
        if args.compact:
            base, = (a for a, _, n in files if n == "ROMD.BIN")
            iso.seek((base - 150)*2048)
            romd = iso.read(3840*2048)
            require(len(romd) == 3840*2048, "Short ROMD file")
    loads = [] if args.compact else None
    union, rows = {}, []
    for folder, drive, last in args.run:
        with Path(drive).open(encoding="ascii") as log:
            rows.append(measure(lambda f: (Path(folder) / f).read_bytes(), log, files,
                                int(last), args.start, union, loads))
    result = dict(runs=rows, union_kib=sizes(union))
    if args.compact:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
        from romd_blk import pack
        result["game_data"] = compact(loads, romd, pack)
    print(json.dumps(result, indent=2))
