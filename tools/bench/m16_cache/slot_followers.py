"""Check whether one program read could carry its likely successor in the same slot."""
import argparse
import json
from pathlib import Path
import struct
import sys

from compare import require, step_records
from drive_overlap import directory
from fight_budget import decode
from opening_programs import requests
from slot_pressure import directory as programs

SECTOR = 2048


def packed_size(data, pack):
    """Four bytes of metadata per independent sector. Check exact reconstruction."""
    sizes = []
    for i in range(0, len(data), SECTOR):
        sector = data[i:i+SECTOR].ljust(SECTOR, b"\0")
        payload = pack(sector)
        if len(payload) >= SECTOR:
            payload = sector
        require(decode(payload, SECTOR) == sector, "Bad sector round trip")
        sizes.append(len(payload))
    return sizes, sum(4 + (n+3)//4*4 for n in sizes)


def position(head, follower, group, first_bytes, extra_bytes, output_bytes):
    """Use actual lookup destinations. Outer group destinations may be redirected."""
    source, cap = map(int, head[5:7])
    dest, target = map(int, follower[5:7])
    require(0 < first_bytes <= cap and 0 < output_bytes <= target, "Invalid program capacity")
    slots = [tuple(map(int, x.split(b":"))) for x in follower[16].split()]
    require(len(slots) == 12 and all(len(slot) == 4 for slot in slots), "Bad slot sample")
    owned = [s for s in slots if s[:2] == (group, source)]
    require(len(owned) <= 1, "Duplicate slot")
    return dict(capacity=cap, remainder=cap-first_bytes-extra_bytes,
                source_present=bool(owned), source_active=bool(owned and owned[0][3]),
                separate=source+cap <= dest or dest+target <= source)


def observe(events, raw, head, follower, first_bytes, extra_bytes, output_bytes):
    it = iter([row for line in raw.splitlines()
               if (row := line.split(b"\t"))[2:4] == [b"load", b"0"]])
    matches = []
    for e in events:
        if e.source == "resident":
            matches.append(None)
            continue
        row = next(it, None)
        require(row and len(row) == 20 and int(row[4]) == e.group and int(row[1]) == e.step
                and e.field <= int(row[0]) <= e.end, "Unmatched lookup")
        matches.append(row)
    require(next(it, None) is None, "Extra lookup")
    observations = []
    for i, e in enumerate(events):
        if not (6 <= e.step <= 4000 and e.group == head and e.source == "disc"):
            continue
        previous = events[i-1] if i else None
        following = events[i+1] if i+1 < len(events) else None
        hit = bool(following and following.step == e.step and following.group == follower
                   and following.source == "disc")
        result = dict(update=e.step-1, previous=previous.group if previous else None,
                      previous_same_update=bool(previous and previous.step == e.step),
                      followed=hit)
        if hit:
            result.update(position(matches[i], matches[i+1], head, first_bytes,
                                   extra_bytes, output_bytes))
        observations.append(result)
    return observations


def plan(ovl, head, follower, pack):
    table = programs(ovl)
    offsets = {g: (start, n) for start, (g, n) in table.items()}
    require(head != follower and head in offsets and follower in offsets, "Invalid pair")
    start, count = offsets[follower]
    size = struct.unpack_from(">H", ovl, 14 + 8*follower)[0]
    chunks, total = packed_size(ovl[start*SECTOR:start*SECTOR+size], pack)
    extra = (total+SECTOR-1)//SECTOR
    return dict(head=head, follower=follower, sectors=offsets[head][1],
                follower_sectors=count, chunks=chunks, packed_bytes=total,
                extra_sectors=extra, spare=extra*SECTOR-total)


def audit(read, table, layout, last):
    step_records(read("step.tsv"), last)
    raw = read("keep.tsv")
    events = requests(raw, read("ldchk.tsv"), table)
    return observe(events, raw, layout["head"], layout["follower"],
                   layout["sectors"]*SECTOR, layout["extra_sectors"]*SECTOR,
                   layout["follower_sectors"]*SECTOR)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("head", type=int)
    parser.add_argument("follower", type=int)
    parser.add_argument("--run", nargs=2, action="append", required=True, metavar=("DIR", "LAST"))
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
    from romd_blk import pack

    with args.iso.open("rb") as image:
        (start, end), = [(a, b) for a, b, name in directory(image) if name == "OVL.BIN"]
        image.seek((start-150)*SECTOR)
        ovl = image.read((end-start)*SECTOR)
    layout = plan(ovl, args.head, args.follower, pack)
    table = programs(ovl)
    rows = []
    for folder, last in args.run:
        require(last in ("4000", "4100"), "Unexpected capture length")
        rows.append(audit(lambda k: (Path(folder)/k).read_bytes(), table, layout, int(last)))
    print(json.dumps(dict(layout=layout, observations=rows), indent=2))
