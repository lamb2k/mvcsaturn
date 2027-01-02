"""Measure M17 execution-slot conflicts and screen paired reads on recorded fights."""
import argparse
from collections import Counter
import json
from pathlib import Path

from action_preload import requirements
from compare import STEP, compare, require, step_records
from drive_overlap import commands, directory
from match_prediction import expanded
from match_stalls import drive_report, scope
from program_admission import lookups
from program_residency import verify_deliveries
from program_slots import CART, LIMITS
from roster_plan import OPENING, select
from slot_pressure import BASES, directory as programs
from sparse_replay import trace

PAIR = (40, 39)
LOW = (11, 18, 233)


def signals(rows, ram):
    """Screen using the last 100-update snapshot. Live gauges must be rechecked."""
    require(len(ram) == ((len(rows)-1)//100+1)*65536, "Wrong RAM sample count")
    pad, reserve = STEP.index("pad"), STEP.index("p2")
    previous = False
    found = []
    for update, row in enumerate(rows):
        pressed = int(row[pad], 16) & 0x440 == 0x440
        if update and pressed and not previous and row[reserve].split(".")[-1] == "0":
            base = update//100*65536
            if min(ram[base+0x3274], ram[base+0x3a74]) >= 2:
                found.append(update)
        previous = pressed
    return found


def tail(raw, start, stop, sizes):
    """Check slot zero at every recorded call and on the samples bracketing the window."""
    require(start < stop and sizes[18] <= 32768 and LIMITS[0]-32768 == 10*2048,
            "Insufficient slot zero tail")
    snapshots = [line.split(b"\t") for line in raw.splitlines()]
    selected = [row for row in snapshots if start <= int(row[0]) <= stop]
    before = [row for row in snapshots if int(row[0]) < start]
    require(before and selected and int(selected[-1][0]) == stop, "Unobserved slot lifetime")
    for row in [before[-1]] + selected:
        group, base, _, _ = map(int, row[16].split()[0].split(b":"))
        require((group, base) == (18, BASES[0]), "Slot zero owner changed")
        if row[2] in (b"group", b"load") and row[3] == b"0":
            require(int(row[5]) != base, "Slot zero overwritten")
    return len(selected)+1


def opportunity(signal, spans, base, calls):
    """Bound the first gap by both the next command and the first program lookup."""
    future = [(a, b, address-base, n) for a, b, _, (address, n) in spans if a >= signal]
    sequence = [row for row in future if row[2] in (384, 419, 414)]
    if [(off, n) for _, _, off, n in sequence[:3]] != [(384, 5), (419, 5), (414, 5)]:
        return None
    start = max([signal] + [b for a, b, _, _ in spans if a < signal < b])
    require(start <= future[0][0], "Overlapping drive commands")
    matches = [(update, group, end) for update, group, hit, end in calls
               if not hit and signal <= end < sequence[2][1]]
    if [g for _, g, _ in matches] != [33, 40, 39] or len({u for u, _, _ in matches}) != 1:
        return None
    require(all(end <= a for (_, _, end), (a, _, _, _) in zip(matches, sequence)),
            "Program read before miss")
    limit = min(future[0][0], matches[0][2])
    return dict(idle_from=start, available=max(0, limit-start), update=matches[0][0],
                request=matches[-1][2], drive_fields=sum(b-a for a, b, _, _ in sequence[1:3]))


def demand(raw, calls, *, control=False):
    """Check wrapper invocations independently of speculative picker attempts."""
    rows = [list(map(int, line.split())) for line in raw.splitlines()]
    require(rows and all(len(r) == 6 for r in rows), "Invalid demand log")
    last = 0
    decisions = []
    for start, end, step, group, slot, cart in rows:
        require(last <= start <= end and 1 <= step <= 4001 and 0 <= group < 240 and
                (slot in range(12) or slot == 255) and cart == int(group == 14 and not control),
                "Wrong picker path")
        last = end
        if group == 14:
            require(0 <= slot < 4 if control else 4 <= slot < 12, "Unexpected group 14 slot")
            decisions.append((step-1, slot))
    require([update for update, _ in decisions] == [u for u, g, _, _ in calls if g == 14 and u >= 0],
            "Unmatched group 14 load")
    return dict(calls=len(rows), group14=decisions)


def screen(read, drive, files, ovl, sizes, last=4000):
    """Diagnostic for other opponents too. This never authorizes a transfer."""
    require(last in (4000, 4100), "Unsupported sample length")
    fields, rows = step_records(read("step.tsv"), last)
    raw = read("keep.tsv")
    table = programs(ovl)
    calls = lookups(raw, read("ldchk.tsv"), table)
    spans = list(commands(drive, files, fields[0]-60))
    (base,) = [a for a, _, name in files if name == "OVL.BIN"]
    require([table[k] for k in (384, 419, 414)] == [(33, 5), (40, 5), (39, 5)],
            "Unexpected program layout")
    durations = Counter(b-a for a, b, _, (_, count) in spans
                        if count == 10 and a >= fields[5] and b < fields[-1])
    candidates = []
    for update in signals(rows, read("ram.bin")):
        window = opportunity(fields[update], spans, base, calls)
        if window:
            window["slot_samples"] = tail(raw, fields[update], window["request"], sizes)
        candidates.append(dict(signal=update, window=window))
    misses = [(u, g) for u, g, hit, _ in calls if 0 <= u < last and not hit]
    bursts = [u for i, (u, g) in enumerate(misses) if g == 33 and
              misses[i+1:i+3] == [(u, 40), (u, 39)]]
    return dict(predictions=candidates, bursts=bursts, ten_sector_durations=dict(durations),
                late_slot_loads=conflicts(calls)), calls


def inspect(read, drive, files, ovl, sizes, *, adapter=False, control=False):
    require(select(read("ram0.bin")) == OPENING, "Wrong stage, roster or assists")
    fields, _ = step_records(read("step.tsv"), 4000)
    result, calls = screen(read, drive, files, ovl, sizes)
    table = programs(ovl)
    disk = drive_report(read, drive, files, table)
    verify_deliveries(read("ldchk.tsv"), fields, disk["programs"], ovl, table)
    result.update(reads=disk["by_file"],
                  paired_reads=[p for p in disk["programs"] if p["group"] in PAIR])
    if adapter or control:
        require(not (adapter and control), "Conflicting wrapper modes")
        result["adapter"] = demand(read("slot238.tsv"), calls, control=control)
        actual = [(int(row[1])-1, int(row[5]), int(row[6])) for line in read("keep.tsv").splitlines()
                  if (row := line.split())[2:5] == [b"load", b"0", b"14"] and int(row[1]) > 0]
        bases = BASES + tuple(CART + k*16384 for k in range(8))
        require(actual == [(u, bases[slot], LIMITS[slot])
                           for u, slot in result["adapter"]["group14"]],
                "Group 14 did not use the selected slot")
    return result


def conflicts(calls):
    """Fixed scoring window for the observed conflict. Never used to dispatch the picker."""
    selected = [(g, hit) for u, g, hit, _ in calls if 3522 <= u < 4000 and g in LOW]
    return {g: dict(reads=selected.count((g, 0)), copies=selected.count((g, 1))) for g in LOW}


def prefix(first, second):
    """Require equal wrapper dispatch up to the one allowed change in group 14."""
    left, right = [[tuple(map(int, row.split())) for row in raw.splitlines()]
                   for raw in (first, second)]
    require(left and right and all(len(r) == 6 for r in left + right), "Missing wrapper records")
    for i, (a, b) in enumerate(zip(left, right)):
        if a != b:
            require(a[0] == b[0] and a[2:4] == b[2:4] and a[3] == 14 and
                    a[5] == 0 and b[5] == 1 and 0 <= a[4] < 4 <= b[4] < 12,
                    "Different calls before group 14")
            return dict(equal=i, update=a[2]-1, field=a[0])
    require(left == right and all(row[3] != 14 for row in left), "Missing decision")
    return dict(equal=len(left), update=None, field=None)


def paired(before, after, logs, files, ovl, sizes):
    left = inspect(before, logs[0], files, ovl, sizes, control=True)
    right = inspect(after, logs[1], files, ovl, sizes, adapter=True)
    first = prefix(before("slot238.tsv"), after("slot238.tsv"))
    require(before("ram0.bin") == after("ram0.bin") and
            len(before("ram.bin")) == 41*65536 and before("ram.bin") == after("ram.bin"),
            "Different saved RAM")
    require(trace(before, 4000)[:3] == trace(after, 4000)[:3], "Different data requests")
    end = first["update"] if first["update"] is not None else 4000
    require(before("step.tsv").splitlines()[:end+2] == after("step.tsv").splitlines()[:end+2],
            "Update divergence before picker decision")
    if first["field"] is None:
        require(logs[0] == logs[1] and all(before(name) == after(name) for name in (
            "visible.bin", "keep.tsv", "ldchk.tsv", "slots.bin", "snd.tsv", "voices.tsv")),
            "No-op arm changed a recording")
    return dict(first_change=first, control=left, trial=right,
                comparison=compare(before, after, placement=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("recording", type=Path)
    parser.add_argument("drive", type=Path)
    parser.add_argument("origin", type=int, nargs="?", choices=(39600, 65000))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--adapter", action="store_true")
    mode.add_argument("--screen", type=int, choices=(4000, 4100), help="Raw trace length")
    mode.add_argument("--against-control", nargs=2, type=Path, metavar=("CONTROL", "DRIVE"))
    args = parser.parse_args()
    if (args.screen is None) == (args.origin is None):
        parser.error("Specify either an input origin or --screen LAST")
    with args.image.open("rb") as image:
        files = directory(image)

        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)

        ovl, cart = get("OVL.BIN"), get("CART.BIN")
    raw = expanded(args.recording)
    read = raw if args.screen else scope(raw, args.origin)[0]
    drive = args.drive.read_text(encoding="ascii").splitlines()
    sizes = requirements(ovl, cart)
    if args.screen:
        result, _ = screen(raw, drive, files, ovl, sizes, args.screen)
    elif args.against_control:
        folder, log = args.against_control
        before = scope(expanded(folder), args.origin)[0]
        result = paired(before, read, [log.read_text(encoding="ascii").splitlines(), drive],
                        files, ovl, sizes)
    else:
        result = inspect(read, drive, files, ovl, sizes, adapter=args.adapter)
    print(json.dumps(result, indent=2))
