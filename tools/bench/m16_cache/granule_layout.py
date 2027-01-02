"""Read-only check for an extra stage table beside Trial 4's original data."""
import argparse
import json
from pathlib import Path

from compare import require
from drive_overlap import directory

SECTOR = 2048
FAD_BIAS = 150


def plan(extents, total, sectors=16):
    """Use ISO logical sectors. Only consider the two adjacent files for relocation."""
    files = {name: (start, stop) for start, stop, name in extents}
    require(len(files) == len(extents) and sectors > 0, "Ambiguous layout")
    previous = 0
    for a, b, name in sorted(extents):
        require(previous <= a < b <= total, "Overlapping or out-of-bounds file")
        previous = b
    chain = ["ROMG.BIN", "MX80.BIN", "MX81.BIN"]
    require(all(name in files for name in chain), "Missing neighbours")
    start, end = files[chain[0]]
    left, right = files[chain[1]], files[chain[2]]
    require(end == left[0] and left[1] == right[0] and left[1] < end + sectors <= right[1],
            "Unexpected neighbours or table size")
    require(end - start <= 0x3fff, "Table offset out of range")
    count = right[1] - end
    cursor = right[1]
    for a, b, name in sorted(extents):
        if a < right[1]:
            continue
        if a - cursor >= count:
            break
        cursor = b
    require(cursor + count <= total, "No relocation space")
    return dict(table_sector=end - start, extra_sectors=sectors,
                source=(end, right[1]), destination=(cursor, cursor + count),
                starts={chain[1]: cursor, chain[2]: cursor + left[1] - left[0]})


def preflight(iso):
    extents = [(a-FAD_BIAS, b-FAD_BIAS, n) for a, b, n in directory(iso)]
    size = iso.seek(0, 2)
    require(size % SECTOR == 0, "Partial sector")
    result = plan(extents, size // SECTOR)
    a, b = result["destination"]
    iso.seek(a * SECTOR)
    require(iso.read((b-a) * SECTOR) == bytes((b-a) * SECTOR), "Nonempty destination")
    return result


def touched(lines, layout):
    total = matches = 0
    for line in lines:
        row = line.split()
        require(len(row) == 17 and row[15] in ("done", "cut"), "Invalid command")
        sector, count = int(row[5]) - FAD_BIAS, int(row[6])
        require(count > 0, "Invalid length")
        total += 1
        if any(sector < end and sector + count > start
               for start, end in (layout["source"], layout["destination"])):
            matches += 1
    require(total, "No drive commands")
    return matches


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("drives", type=Path, nargs="*")
    args = parser.parse_args()
    with args.iso.open("rb") as f:
        layout = preflight(f)
    print(json.dumps(layout))
    for path in args.drives:
        with path.open(encoding="ascii") as f:
            print(path, touched(f, layout))
