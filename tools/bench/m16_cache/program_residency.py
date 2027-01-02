"""Host screen for whole OVL programs in the otherwise unused ROMD 5412 tail.

Exposure is the intersection of recorded transfers with closed picture holds
of at least 30 fields. Repeats include earlier completed transfers in setup.
This does not simulate new cache behavior, decoder cost or time saved.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import sys

from action_preload import requirements, screen
from compare import require, step_records
from drive_overlap import directory
from match_stalls import drive_report
from partner_preload import loader_sum
from retain_padding import carrier, LIMIT, SOURCE, TAIL
from slot_followers import packed_size
from slot_pressure import directory as programs

# Proposed layout. Packet version and count plus one group/length/sum
# descriptor per program. The independent chunk costs include their headers.
HEADER = 8
ENTRY = 8


def summarize(events):
    counts = Counter()
    for e in events:
        require(0 <= e["held"] <= e["duration"], "Invalid held fields")
        kind = "repeat" if e["repeat"] else "first"
        counts[kind] += 1
        counts[kind+"_held"] += e["held"]
    return dict(first=counts["first"], repeat=counts["repeat"],
                first_held=counts["first_held"], repeat_held=counts["repeat_held"],
                held=counts["first_held"]+counts["repeat_held"])


def choose(rows, budget):
    """Exact 0/1 fit by total held overlap, then recurring overlap, then cost."""
    require(0 <= budget <= LIMIT, "Invalid carrier budget")
    states = {0: (0, 0, ())}
    seen = set()
    for item in sorted(rows, key=lambda v: v["group"]):
        g, cost = item["group"], item["bytes"]
        require(g not in seen and cost > 0, "Invalid program list")
        seen.add(g)
        if not item["held"]:
            continue
        for n, (score, repeats, prior) in list(states.items()):
            after = n + cost + (HEADER if not prior else 0)
            if after > budget:
                continue
            result = score+item["held"], repeats+item["repeat_held"], prior+(g,)
            if after not in states or result[:2] > states[after][:2]:
                states[after] = result
    size = max(states, key=lambda n: (*states[n][:2], -n))
    held, repeat, groups = states[size]
    return dict(groups=list(groups), bytes=size, remaining=budget-size,
                held=held, repeat_held=repeat, first_held=held-repeat)


def size_of(payload, pack=None):
    require(payload and len(payload) % 4 == 0, "Bad overlay size")
    raw = len(payload)
    if pack is not None:
        chunks, size = packed_size(payload, pack)
        if size < raw:
            return dict(raw=raw, bytes=size+ENTRY, storage="packed", chunks=chunks)
    return dict(raw=raw, bytes=raw+ENTRY, storage="raw")


def verify_deliveries(log, steps, events, ovl, table):
    """Tie the offered image and every complete in-window program transfer together."""
    loaded = []
    for line in log.splitlines():
        row = line.split()
        if row[3] != b"OVL.BIN" or not steps[5] < int(row[0]) <= steps[-1]:
            continue
        offset, count = map(int, row[4:6])
        require(offset in table and table[offset][1] == count, "Different program extent")
        payload = ovl[offset*2048:(offset+count)*2048]
        require(len(row) == 9 and row[2] == b"read" and int(row[6]) == len(payload)
                and row[7] == b"same" and int(row[8], 16) == int(loader_sum(payload), 16),
                "Unverified program delivery")
        loaded.append(table[offset][0])
    require(loaded == [e["group"] for e in events], "Program delivery order differs")


def report(ovl, cart, romd, files, recordings, *, budget=LIMIT, pack=None):
    """recordings maps a distinct input name to (read(filename), drive lines)."""
    require(recordings and 0 <= budget <= LIMIT, "Missing input or invalid budget")
    block = romd[SOURCE*2048:(SOURCE+4)*2048]
    carrier(block)
    require(not any(block[TAIL:]), "Opening padding already used")
    table = programs(ovl)
    limits = requirements(ovl, cart)
    sizes = {g: (start, struct.unpack_from(">H", ovl, 14+8*g)[0])
             for start, (g, _) in table.items()}
    routes, summaries = {}, {}
    for label, (read, lines) in recordings.items():
        ram = read("ram0.bin")
        require(len(ram) == 65536 and ram[0x4113] == 3 and
                struct.unpack_from(">4H", ram, 0x40b0) == (18, 36, 38, 2) and
                struct.unpack_from(">2H", ram, 0x40d8) == (16, 56), "Different matchup")
        steps, _ = step_records(read("step.tsv"), 4000)
        offered = [row for line in read("ldchk.tsv").splitlines()
                   if (row := line.split())[3:5] == [b"ROMD.BIN", str(SOURCE).encode()]
                   and steps[0] <= int(row[0]) < steps[-1]]
        require(len(offered) == 1 and int(offered[0][0]) < steps[1] and
                offered[0][5:] == [b"4", b"8192", b"same", loader_sum(block)],
                "Unverified opening transfer")
        slots = screen(read("keep.tsv"), limits, 3, blocks=True)
        require(0 not in slots["first_conflict"], "Slot zero tail reclaimed")
        events = drive_report(read, lines, files, table)["programs"]
        verify_deliveries(read("ldchk.tsv"), steps, events, ovl, table)
        routes[label] = events
        summaries[label] = summarize(events)
    rows = []
    for g in sorted({e["group"] for events in routes.values() for e in events}):
        start, n = sizes[g]
        row = dict(group=g, sector=start, sectors=(n+2047)//2048)
        matching = {label: [e for e in events if e["group"] == g]
                    for label, events in routes.items()}
        row.update(summarize(e for events in matching.values() for e in events))
        row.update(size_of(ovl[start*2048:start*2048+n], pack))
        row["by_input"] = {label: summarize(events) for label, events in matching.items()}
        row["fits"] = row["bytes"] + HEADER <= budget
        rows.append(row)
    rows.sort(key=lambda v: (-v["held"], -v["repeat_held"], v["bytes"], v["group"]))
    plan = choose(rows, budget)
    plan["by_input"] = {label: summarize(e for e in events if e["group"] in plan["groups"])
                        for label, events in routes.items()}
    return dict(budget=budget, inputs=summaries, ranked=rows, selected=plan,
                metric="Observed long-hold overlap in fields, not predicted savings")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("--trace", nargs=3, action="append", required=True,
                        metavar=("LABEL", "DIRECTORY", "DRIVE"))
    parser.add_argument("--budget", type=int, default=LIMIT)
    parser.add_argument("--packed", action="store_true")
    args = parser.parse_args()
    pack = None
    if args.packed:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker"/"data"))
        from romd_blk import pack
    recordings = {}
    for label, path, log in args.trace:
        require(label not in recordings, "Duplicate label")
        recordings[label] = (lambda name, p=Path(path): (p/name).read_bytes(),
                             Path(log).read_text().splitlines())
    with args.iso.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, filename in files if filename == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        result = report(get("OVL.BIN"), get("CART.BIN"), get("ROMD.BIN"), files,
                        recordings, budget=args.budget, pack=pack)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
