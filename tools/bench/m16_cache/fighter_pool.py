"""Count resident graphics pages and encoded tile lengths without exporting art."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require, step_records
from drive_overlap import directory
from tile_index import events


def samples(data, begin, end):
    require(data and len(data) % 5352 == 0, "Incomplete program samples")
    result = []
    for pos in range(0, len(data), 2676):
        field, = struct.unpack_from(">I", data, pos)
        if begin <= field < end:
            result.append(data[pos+1968:pos+1968+691])
    require(result, "No pool samples")
    return result


def sizes(blob):
    """Inspect an MVT6 length directory, counting blank entries separately."""
    require(len(blob) >= 96 and len(blob) % 4096 == 0 and blob[:4] == b"MVT6", "Bad pack")
    n, slots, _, seg, lengths = struct.unpack_from(">5I", blob, 8)
    body, used = struct.unpack_from(">II", blob, 36)
    require(0 < n <= 96 and 96 <= seg and seg + 12*n <= lengths and
            lengths + slots <= body <= used <= len(blob), "Bad directory")
    result = {}
    ranges = set()
    for j in range(n):
        key, count, begin = struct.unpack_from(">III", blob, seg+12*j)
        require(count and begin + count <= slots and key + count <= 262144, "Invalid tile range")
        require(ranges.isdisjoint(range(begin, begin+count)), "Overlapping length indices")
        ranges.update(range(begin, begin+count))
        for i in range(count):
            require(key+i not in result, "Duplicate tile")
            result[key+i] = blob[lengths+begin+i]
    require(len(result) == slots, "Missing tile lengths")
    return result


def encoded_ranges(blob):
    """Map nonblank tile keys to half-open byte intervals without decoding art."""
    slots = len(sizes(blob))
    count, _, _, seg = struct.unpack_from(">4I", blob, 8)
    keys = [None]*slots
    for j in range(count):
        key, n, start = struct.unpack_from(">III", blob, seg+12*j)
        keys[start:start+n] = range(key, key+n)
    lens, groups, _, body, used = struct.unpack_from(">5I", blob, 24)
    require(lens+slots <= groups and groups+4*((slots+15)//16) <= body,
            "Invalid tile group table")
    spans = {}
    for i in range(0, slots, 16):
        start, = struct.unpack_from(">I", blob, groups+4*(i//16))
        # Each group has its own origin. The writer can overlap filler slots.
        end = body+start
        for index, length in enumerate(blob[lens+i:lens+min(i+16, slots)], i):
            # A one-byte filler advances the next offset, but is not a tile.
            if length > 1:
                require(end+length <= used, "Tile extends beyond file")
                spans[keys[index]] = (end, end+length)
            end += length
    return spans


def duplicate_bytes(blob):
    """Count identical encoded spans within one file, without decoding tiles."""
    seen = set()
    saved = 0
    for start, end in encoded_ranges(blob).values():
        span = bytes(blob[start:end])
        if span in seen:
            saved += end-start
        seen.add(span)
    return saved


def collect(read, last):
    require(last in (4000, 4100), "Expected stage 3 recording")
    fields, _ = step_records(read("step.tsv"), last)
    lo, hi = fields[5], fields[4000]
    require(struct.unpack_from(">I", read("rkpg.bin"))[0] == 691, "Different pool size")
    rows = samples(read("rk.bin"), lo, hi)
    steady = {i for i, value in enumerate(rows[0]) if value in (4, 5, 8, 9)}
    for row in rows:
        counts = Counter(row)
        require([counts[i] for i in (1, 4, 5, 8, 9)] == [0, 136, 115, 135, 118]
                and all(row[i] == rows[0][i] for i in steady), "Unexpected residency")
    require(max(row.count(2) for row in rows) == 83, "Unexpected fifth allocation")
    seen = set()
    for field, op, key, _ in events(read("slots.bin")):
        if lo <= field < hi and op in ("look", "inline", "fetch"):
            seen.add(key)
    require(field >= hi and seen, "Incomplete tile observations")
    return seen, len(rows)


def census(iso, seen):
    files = directory(iso)
    result = {}
    for name in ("MX01.BIN", "MX03.BIN", "MX06.BIN", "MX09.BIN", "MX30.BIN"):
        (start, end), = [(a, b) for a, b, n in files if n == name]
        iso.seek((start-150)*2048)
        blob = iso.read((end-start)*2048)
        lengths = sizes(blob)
        payload = {k: n for k, n in lengths.items() if n > 1}
        result[name] = dict(pages=len(blob)//4096, entries=len(lengths), nonblank=len(payload),
                            encoded_bytes=sum(payload.values()),
                            duplicate_bytes=duplicate_bytes(blob),
                            observed_bytes=sum(n for k, n in payload.items() if k in seen))
    require(sum(r["pages"] for r in result.values()) == 587, "Different pack set")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("--run", nargs=2, required=True, action="append", metavar=("DIR", "LAST"))
    args = parser.parse_args()
    all_keys, counts = set(), []
    for path, last in args.run:
        keys, count = collect(lambda f: (Path(path) / f).read_bytes(), int(last))
        counts.append(count)
        all_keys.update(keys)
    with args.iso.open("rb") as iso:
        print(json.dumps(dict(samples=counts, packs=census(iso, all_keys)), indent=2))
