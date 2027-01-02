"""Estimate the cost of carrying repeated data misses with one program pair."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import STEP, require, requests, step_records
from drive_overlap import directory
from opening_programs import requests as outer_calls
from slot_pressure import directory as programs
from slot_followers import observe, SECTOR

# Use the actual raw program sectors and leave one KiB for metadata.
PAIR = (14, 209)
TRIGGER = 207


def window(read, table, last, training):
    fields, steps = step_records(read("step.tsv"), last)
    ram = read("ram0.bin")
    expected = ((18, 36, 38, 40), 3) if training else ((18, 36, 38, 2), 0)
    require(len(ram) == 65536 and (struct.unpack_from(">4H", ram, 0x40b0), ram[0x4113])
            == expected and not read("store_bad.txt"), "Wrong or incomplete fight")
    keep = read("keep.tsv")
    events = outer_calls(keep, read("ldchk.tsv"), table)
    sizes = {g: n*SECTOR for g, n in table.values()}
    first, second = (sizes[g] for g in PAIR)
    rows = observe(events, keep, *PAIR, first, second, second)
    hits = [row for row in rows if row["previous"] == TRIGGER and row["previous_same_update"]]
    require(len(hits) == 1 and hits[0]["followed"], "Expected one triggered pair")
    row = hits[0]
    require(row["source_present"] and row["separate"], "No distinct source slot")
    start = row["update"]
    require(start+8 <= 4000, "Short observation")
    head, = [e for e in events if e.group == PAIR[0] and e.step == start+1 and e.source == "disc"]
    lo, hi = head.end, fields[start+8]
    require(fields[start] <= lo < hi, "Unexpected end of head program")
    ranks = read("ranks.bin")
    calls = requests(ranks, lo, hi)
    answers = Counter()
    for line in read("answers.tsv").splitlines():
        x = line.split()
        require(len(x) >= 6 and x[5] == b"same", "Unverified answer")
        a, b, sector, offset, n = map(int, x[:5])
        if lo <= a < hi and a <= b <= hi:
            answers[sector, offset, n] += 1
    misses = Counter()
    for key, hit, timed in calls:
        if timed and not hit and key[2] == 1024:
            require(answers[key] > misses[key], "Missing fill answer")
            misses[key] += 1
    # Reject other lookups using this memory before the window closes.
    entries = [r for line in keep.splitlines() if (r := line.split(b"\t"))[2:4] == [b"load", b"0"]]
    addr, = [int(r[5]) for r in entries if int(r[1]) == start+1 and int(r[4]) == PAIR[0]]
    for r in entries:
        if lo <= int(r[0]) < hi:
            dest, cap = map(int, r[5:7])
            require(dest+cap <= addr or dest >= addr+row["capacity"], "Source slot reused")
    return dict(update=start, pads=tuple(x[STEP.index("pad")] for x in steps[:4001]),
                misses=misses, capacity=row["capacity"], program_bytes=first+second)


def forecast(training, target):
    require(len(training) == 3 and len({s["pads"] for s in [*training, target]}) == 4,
            "Expected three distinct inputs and a separate check")
    votes = Counter(key for run in training for key in run["misses"])
    selected = sorted(key for key, n in votes.items() if n >= 2)
    require(selected and all(0 <= sector < 3840 and offset in (0, 1024) and n == 1024
                             for sector, offset, n in selected), "Invalid data ranges")
    used = target["program_bytes"] + sum(n for _, _, n in selected) + 1024
    total = (used+SECTOR-1)//SECTOR*SECTOR
    capacity = min(run["capacity"] for run in [*training, target])
    require(total <= capacity, "Combined read exceeds slot")
    return dict(ranges=[(*key, votes[key]) for key in selected],
                target_update=target["update"], target_misses=sum(target["misses"].values()),
                covered=sum(target["misses"][key] for key in selected),
                unused=sum(key not in target["misses"] for key in selected),
                sectors=total//SECTOR, minimum_free=capacity-total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("training", type=Path, nargs=3)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    with args.iso.open("rb") as image:
        (start, end), = [(a, b) for a, b, name in directory(image) if name == "OVL.BIN"]
        image.seek((start-150)*SECTOR)
        table = programs(image.read((end-start)*SECTOR))
    def collect(folder, training):
        return window(lambda key: (folder/key).read_bytes(), table, 4000, training)
    print(json.dumps(forecast([collect(p, True) for p in args.training],
                              collect(args.target, False)), indent=2))
