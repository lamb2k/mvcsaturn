"""Check metadata and estimate first-use coverage on the Trial 4 stage 3 trace."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require, step_records
from drive_overlap import directory
from effect_delays import effects

# Even roster numbers are twice the character index in maker/tools/gfx/artz_cover.py.
# These are preload candidates only. Do not substitute playback commands.
BASE = {36: 12, 38: 6, 40: 2}
STREAM_BASE = 0x68000
EFFECT_CAPACITY = STREAM_BASE - 32
PRELOAD_CAPACITY = EFFECT_CAPACITY - 4096 - 32768


def metadata(raw):
    require(len(raw) >= 32 and raw[:4] == b"MVA4", "Expected compact sound table")
    _, count, tracks, files, ordered, _, start = struct.unpack_from(">7H", raw, 4)
    table = start+10*count
    first = table+16*files
    pos = first+2*ordered
    require(count == ordered == 647 and files == 18 and start == 9422 and
            pos+64+16*tracks == int.from_bytes(raw[24:26], "big") <= len(raw) <= 32768,
            "Unexpected Trial 4 layout")
    clips = []
    for off in range(start, table, 10):
        loc, samples, _, density = struct.unpack_from(">IHHH", raw, off)
        require(samples and loc>>24 < files and not loc & 1, "Bad clip")
        clips.append((loc>>24, loc & 0xffffff, (samples+1) & ~1, density))
    order = struct.unpack_from(f">{count}H", raw, first)
    require(sorted(order) == list(range(count)), "Invalid clip order")
    banks = []
    cursor = 0
    for i in range(files):
        name, index, n, length = struct.unpack_from(">8sHHI", raw, table+16*i)
        require(name.strip() == f"SND{2*i:02}".encode() and cursor == index and
                0 < n <= count-index, "Unexpected sound file")
        group = order[index:index+n]
        end = 0
        for k in group:
            bank, offset, size, _ = clips[k]
            require(bank == i and end <= offset and offset+size <= length, "Invalid clip span")
            end = offset+size
        banks.append(group)
        cursor += n
    require(cursor == count, "Incomplete sound banks")
    mapping = raw[pos:pos+64]
    require(all(i == 255 or i < files for i in mapping), "Invalid sound bank")
    return clips, banks, mapping


def plan(meta, roster, aliases=False, budget=128*1024):
    clips, banks, mapping = meta
    require(len(roster) == 4 and all(0 <= k < 64 for k in roster), "Invalid roster")
    active = [0]
    for i in (0, 2, 1, 3):
        k = roster[i]
        bank = mapping[k]
        if aliases and bank == 255 and k in BASE:
            bank = mapping[BASE[k]]
        if bank != 255 and bank not in active:
            active.append(bank)
    require(len(active) > 1, "Boot plan has a different budget")
    heads = {b: 0 for b in active}
    sizes = dict(heads)
    chosen = set()
    used = 0
    while True:
        available = [b for b in active if heads[b] < len(banks[b])]
        if not available:
            break
        b = max(available, key=lambda i: clips[banks[i][heads[i]]][3])
        k = banks[b][heads[b]]
        _, offset, size, density = clips[k]
        charge = size if density < 0xfffe else 0
        if used+charge > budget:
            heads[b] = len(banks[b])
            continue
        used += charge
        chosen.add(k)
        sizes[b] = offset+size
        heads[b] += 1
    start = (32+sum(sizes.values())+4096+511) & ~511
    require(start+32768 <= STREAM_BASE, "Insufficient demand cache")
    return chosen, dict(prefixes=sizes, charged=used, clips=len(chosen),
                        ring_base=start, ring_bytes=STREAM_BASE-start)


def verify_trial(meta, read, result, start):
    """Specific to the in-memory experiment with the original stage 3 selection."""
    rows = [tuple(map(int, line.split())) for line in read("aliases96.tsv").splitlines()]
    require(len(rows) == 5 and len(rows[0]) == 6 and rows[1] == (2, 0), "Incomplete hint log")
    frame, step, cap, pointer, magic, sequence = rows[0]
    require(frame == 6803 and start == 6942 and step == 0 and cap == 15
            and (pointer & 0x7ffffff) == 0x5a7c442
            and magic == 0x4d564134 and sequence == 2, "Unexpected hint installation")
    clips, _, mapping = meta
    for row, (fighter, base) in zip(rows[2:], BASE.items(), strict=True):
        require(mapping[fighter] == 255 and mapping[base] == base//2 and
                row == (fighter, base, (mapping[base]<<8) | 255), "Unexpected hint")
    require(result["roster"] == [18, 36, 38, 40] and
            result["ring_base"] in result["observed_ring_bases"], "Different plan")
    positions = {}
    address = 32
    for bank, length in result["prefixes"].items():
        positions[bank] = address
        address += length
    bank, offset, size, _ = clips[623]
    require(offset+size <= result["prefixes"][bank], "Effect not covered")
    expected = positions[bank]+offset
    starts = [int(row[8]) for line in read("voices.tsv").splitlines()
              if (row := line.split())[0] == b"K" and int(row[4]) == 623]
    require(starts and all(p == expected for p in starts), "Unexpected effect address")
    return dict(address=expected, starts=len(starts))


def batches(prefixes, raw, loader):
    """Reconcile the five-file replan with the verified loader completions."""
    events = [tuple(map(int, line.split())) for line in raw.splitlines()]
    require(events and all(len(row) == 5 for row in events)
            and list(prefixes) == [0, 9, 3, 6, 1], "Unexpected plan")
    require(events[0][1:] == (0, 0, 2, 2), "Changed opening batch")
    expected = []
    for index, (bank, size) in enumerate(prefixes.items()):
        if bank == 0:
            continue  # The shared prefix already fits within the previous plan.
        sectors = (size+2047)//2048
        pos = 0
        while pos < sectors:
            count = min(8 if expected else 2, sectors-pos)
            expected.append((index, f"SND{2*bank:02}.BIN".encode(), pos, count))
            pos += count
    # Completing the last file increments plan_cur. The next call acknowledges
    # the completed plan without issuing a read and bounds the last response.
    require(len(events) == len(expected)+1, "Unexpected service count")
    reads = []
    for line in loader.splitlines():
        t = line.split()
        require(len(t) == 9 and t[7] == b"same", "Unverified loader response")
        if t[3].startswith(b"SND"):
            reads.append((int(t[0]), t[3], int(t[4]), int(t[5])))
    for i, (frame, step, index, old, new) in enumerate(events):
        require(frame >= 6803 and (not i or step > 0) and (old, new) == (2, 8 if i else 2) and
                (not i or (frame > events[i-1][0] and step >= events[i-1][1])),
                "Invalid service entry")
        if i == len(expected):
            require(index == 5, "Expected end of plan")
            break
        target, name, pos, n = expected[i]
        require(index == (target if i else 0), "Different plan position")
        stop = events[i+1][0]
        matches = [r for r in reads if frame <= r[0] <= stop and r[1:] == (name, pos, n)]
        require(len(matches) == 1, "Missing or repeated planned read")
    return dict(reads=len(expected), sectors=sum(row[3] for row in expected))


def audit(meta, read, last, aliases, verify=False):
    fields, _ = step_records(read("step.tsv"), last)
    require(last in (4000, 4100) or
            (last == 4001 and fields[4000] == fields[4001]), "Unexpected sound trace tail")
    ram = read("ram0.bin")
    require(len(ram) == 65536, "Unexpected opening RAM")
    roster = list(struct.unpack_from(">4H", ram, 0x40b0))
    chosen, result = plan(meta, roster, aliases)
    voices = effects(read, last)
    requests = Counter(e["clip"] for e in voices)
    clips, _, mapping = meta
    require(all(0 <= k < len(clips) for k in requests), "Unknown clip")
    ring = [list(map(int, t[3:5])) for line in read("voices.tsv").splitlines()
            if (t := line.split())[0] == b"C" and fields[0] <= int(t[1]) <= fields[4000]]
    require(ring and all(a+b == STREAM_BASE for a, b in ring), "Invalid demand ring")
    seq = []
    for line in read("phase.tsv").splitlines():
        t = line.split()
        require(len(t) == 33, "Invalid plan trace")
        frame, number, count, index, bank, span = (int(t[i]) for i in (1, 15, 18, 19, 20, 21))
        if index < count and span:
            entry = [number, bank, span]
            if not seq or seq[-1][1:] != entry:
                seq.append([frame-fields[0]] + entry)
    standard, _ = plan(meta, roster)
    result.update(roster=roster, unmapped=[k for k in roster if mapping[k] == 255],
                  diagnostic_tail=last == 4001,
                  observed_plan_samples=seq, observed_ring_bases=sorted({a for a, _ in ring}),
                  requests_by_file=Counter(clips[e["clip"]][0] for e in voices),
                  requested=sum(requests.values()), in_prefix=sum(requests[k] for k in chosen),
                  newly_covered=sum(requests[k] for k in chosen-standard),
                  displaced=sum(requests[k] for k in standard-chosen),
                  first_623_in_prefix=623 in chosen)
    if verify:
        require(aliases, "Verify with the hint model")
        result["effect_623"] = verify_trial(meta, read, result, fields[0])
    return result


def from_image(path):
    with path.open("rb") as iso:
        (a, b), = [(a, b) for a, b, name in directory(iso) if name == "SNDTAB.BIN"]
        iso.seek((a-150)*2048)
        return metadata(iso.read((b-a)*2048))


def footprint(meta, requested):
    """Size full, word-aligned effects, including requests that never started."""
    clips, _, _ = meta
    ids = set(requested)
    require(ids and all(0 <= k < len(clips) for k in ids), "Invalid effect set")
    prefixes = {}
    total = 0
    for k in ids:
        bank, offset, size, _ = clips[k]
        total += size
        prefixes[bank] = max(prefixes.get(bank, 0), offset+size)
    return dict(distinct=len(ids), packed_bytes=total, prefix_bytes=sum(prefixes.values()),
                excess_with_reserve=max(0, total-PRELOAD_CAPACITY),
                excess_without_reserve=max(0, total-EFFECT_CAPACITY))


def residency(meta, recordings):
    union = set()
    runs = []
    roster = None
    for path, last in recordings:
        require(last in (4000, 4100), "Invalid recording length")
        def read(name):
            return (path/name).read_bytes()
        ram = read("ram0.bin")
        require(len(ram) == 65536, "Unexpected opening RAM")
        picks = struct.unpack_from(">4H", ram, 0x40b0)
        require(all(k < 64 for k in picks) and roster in (None, picks), "Different roster")
        roster = picks
        ids = {event["clip"] for event in effects(read, last)}
        runs.append(footprint(meta, ids))
        union.update(ids)
    return dict(roster=roster, runs=runs, union=footprint(meta, union),
                with_reserve=PRELOAD_CAPACITY, without_reserve=EFFECT_CAPACITY)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("recording", type=Path, nargs="?")
    parser.add_argument("--run", nargs=2, action="append", metavar=("DIR", "LAST"),
                        help="size the union of requested effects across matching rosters")
    parser.add_argument("--last", type=int, choices=(4000, 4100, 4001), default=4000,
                        help="4001 only for sound diagnostics with a shared final field")
    parser.add_argument("--aliases", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--batches", action="store_true")
    args = parser.parse_args()
    if args.run:
        if args.recording or args.verify or args.aliases or args.batches:
            parser.error("use --run DIR LAST separately from a plan check")
        result = residency(from_image(args.image), [(Path(p), int(n)) for p, n in args.run])
    else:
        if not args.recording:
            parser.error("supply a recording or --run DIR LAST")
        def read(name):
            return (args.recording/name).read_bytes()
        result = audit(from_image(args.image), read, args.last, args.aliases, args.verify)
        if args.batches:
            require(args.verify, "Check the preload hints first")
            result["batches"] = batches(result["prefixes"], read("plan97.tsv"), read("ldchk.tsv"))
    print(json.dumps(result, indent=2))
