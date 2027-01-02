"""Audit paid setup and SH-2 reconstruction for the seven-block experiment."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from action_blocks import BLOCKS, block_returns
from action_preload import BASES, compact, layout, requirements, screen
from action_trial import digest
from compare import require, step_records
from drive_overlap import commands, directory
from opening_programs import requests
from slot_pressure import directory as programs

CODE = {0: "511c40fa9447c7b386b96a84fe2f62226c6eff9c76624cba627a2aabc476ea98",
        3: "d8f353134ef999a59d75741693fed9c694a8132e61d23f6abc75948874155833"}


def package(romd, stage, code):
    require(stage in CODE and hashlib.sha256(code).hexdigest() == CODE[stage],
            "Different reconstruction code")
    blob, _ = compact(romd)
    require(not any(blob[34176:]) and len(code) <= 640, "Code overlaps data")
    return blob[:34176] + code + bytes(640-len(code))


def setup(rows, transfers, intervals, base, blob, stage, opening):
    """Bind each fragment to an actual drive command and byte-checked read."""
    plan = layout(stage, blocks=True)
    third, offset, _ = plan[2]
    require(len(rows) >= 2 and rows[0][0] == b"boot" and rows[1][0] == b"ready",
            "Missing preload")
    boot, step, scene, stub, entry = map(int, rows[0][1:])
    ready, end_step = map(int, rows[1][1:])
    require(step == end_step == 0 and scene == stage and boot <= ready < opening
            and stub == BASES[5-third]+24000 and entry == BASES[third]+offset+13696,
            "Wrong setup location")
    active = [(a, b, label, key) for a, b, label, key in intervals if boot <= a <= ready]
    reads = [x for x in transfers if boot <= int(x[0]) <= ready]
    require(len(active) == len(reads) == 4, "Unexpected setup transfer count")
    pos, ticks = 8196, []
    for i, (row, (a, b, label, extent)) in enumerate(zip(reads, active)):
        n = 4 if i == 0 else plan[i-1][2]
        require(label.endswith("_data") and not label.startswith("cut") and
                extent == (base+pos, n) and a <= b <= int(row[0]) <= ready,
                "Wrong drive extent")
        require(len(row) == 9 and row[1:4] == [b"S", b"read", b"ROMD.BIN"]
                and list(map(int, row[4:7])) == [pos, n, n*2048] and row[7] == b"same",
                "Bad setup read")
        if i:
            start = (pos-8200)*2048
            require(int(row[8], 16) == digest(blob[start:start+n*2048]),
                    "Changed preload bytes")
            ticks.append(b-a)
        pos += n
    return dict(start=boot, ready=ready, fragment_fields=ticks,
                after_original=ready-int(reads[0][0]))


def copies(rows, fields, check, intervals, base, lifetime=False):
    """Require paired reconstruction calls before the first slot conflict."""
    pending = None
    trigger = None
    expired = None
    result = []
    previous = 0
    for kind, *values in rows:
        field, step, *args = map(int, values)
        require(previous <= field and 1 <= step <= 4000 and
                fields[step-1] <= field <= fields[step], "Off-window adapter event")
        previous = field
        if kind == b"expire":
            group, slot = args
            require(pending is None and expired is None and
                    check["first_conflict"].get(slot) == (step-1, group) and
                    step-1 == min(x[0] for x in check["first_conflict"].values()),
                    "Wrong slot expiry")
            expired = step-1
            continue
        require(expired is None, "Used expired preload")
        if kind == b"arm":
            require(not args and trigger is None and check["triggers"][:1] == [step-1],
                    "Unmatched action")
            trigger = step-1
            continue
        index, block = args
        require(trigger is not None and trigger <= step-1 and (lifetime or step-1 < trigger+8)
                and 0 <= index < len(BLOCKS) and BLOCKS[index] == block,
                "Invalid block or window")
        if kind == b"begin":
            require(pending is None, "Overlapping reconstruction")
            pending = field, step, block
        else:
            require(kind == b"end" and pending and pending[1:] == (step, block),
                    "Unmatched return")
            start = pending[0]
            require(not any(start <= a <= field and addr == base+block
                            for a, _, _, (addr, _) in intervals), "Also read from disc")
            result.append((start, field, step, block))
            pending = None
    require(pending is None and bool(check["first_conflict"]) == (expired is not None),
            "Incomplete adapter trace")
    expected = next((t for t in check["triggers"] if expired is None or t < expired), None)
    require(trigger == expected, "Missing action trigger")
    return trigger, expired, result


def audit(read, keep, loader, table, fields, log, *, files, sizes, romd, code, lifetime=False):
    ram = read("ram0.bin")
    require(len(ram) == 65536 and not read("store_bad.txt"), "Bad RAM or store failure")
    stage = ram[0x4113]
    require(stage in CODE and struct.unpack_from(">4H", ram, 0x40b0) ==
            (18, 36, 38, 40 if stage else 2), "Unexpected matchup")
    blob = package(romd, stage, code)
    base, = [a for a, _, name in files if name == "ROMD.BIN"]
    rows = [line.split() for line in read("stage176.tsv").splitlines()]
    require(rows and all(rows), "Missing adapter log")
    with log.open(encoding="ascii") as stream:
        intervals = list(commands(stream, files, int(rows[0][1])))
    transfers = [line.split() for line in loader.splitlines()]
    result = setup(rows, transfers, intervals, base, blob, stage, fields[0])
    original = next(x for x in transfers if result["start"] <= int(x[0]) <= result["ready"])
    require(int(original[8], 16) == digest(romd[8196*2048:8200*2048]),
            "Changed original read")
    check = screen(keep, sizes, stage, blocks=True)
    step, expired, rebuilt = copies(rows[2:], fields, check, intervals, base, lifetime)
    events = requests(keep, loader, table)
    if step is not None:
        groups = [e.group for e in events if e.step == step+1]
        require(any(groups[i:i+3] == [207, 14, 209] for i in range(len(groups)-2)),
                "Wrong program sequence")
    result.update(step=step, expired=expired, served=block_returns(read, rebuilt, romd),
                  copy_fields=sum(b-a for a, b, _, _ in rebuilt))
    return events, result


def single(read, log, last, *, files, sizes, romd, code, table, lifetime=False):
    from burst_retention import closed_programs
    fields, _ = step_records(read("step.tsv"), last)
    keep, _ = closed_programs(read("keep.tsv"), fields[4000])
    loader = b"".join(line for line in read("ldchk.tsv").splitlines(keepends=True)
                      if int(line.split()[0]) < fields[4000])
    _, result = audit(read, keep, loader, table, fields, log, files=files, sizes=sizes,
                      romd=romd, code=code, lifetime=lifetime)
    result.update(opening=fields[0], fifth=fields[5])
    return result


def pair(control, trial, logs, origin, *, files, sizes, romd, code, table, lifetime=False,
         extend_window=False):
    from functools import partial
    from burst_retention import compare
    last = 4100 if origin == 39600 else 4000
    focus = {39600: 845, 3948: 1259, 8240: 987}[origin]
    common = dict(files=files, sizes=sizes, romd=romd, code=code)
    passive = single(control, logs[0], last, table=table, **common)
    require(passive["step"] == focus, "Different control trigger")
    if extend_window:
        earlier = control("stage176.tsv").splitlines()
        require(lifetime and passive["served"] and
                trial("stage176.tsv").splitlines()[:len(earlier)] == earlier,
                "Different initial copies")
    else:
        require(not passive["served"], "Expected unused control")
    result = compare(control, trial, logs, files, table, None, origin, focus,
                     package_audit=partial(audit, lifetime=lifetime, **common))
    trial_info = result["package"]
    if extend_window:
        require(len(trial_info["served"]) > len(passive["served"]) and
                trial_info["served"][:len(passive["served"])] == passive["served"],
                "No verified additional copies")
    require(trial_info["served"] and all(trial_info[k] == passive[k]
            for k in ("step", "start", "ready", "fragment_fields", "after_original")),
            "Unmatched setup or no deliveries")
    result["setup"] = passive
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("code", type=Path, help="Compiled reconstruction binary for this stage")
    parser.add_argument("trial", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--control", type=Path, nargs=2, metavar=("DIR", "LOG"))
    parser.add_argument("--origin", type=int, choices=(39600, 3948, 8240), required=True)
    parser.add_argument("--lifetime", action="store_true", help="Allow reuse until expiry")
    parser.add_argument("--extend-window", action="store_true",
                        help="Compare lifetime reuse against the eight-update control")
    args = parser.parse_args()
    if args.extend_window and not (args.control and args.lifetime):
        parser.error("--extend-window requires --control and --lifetime")
    with args.iso.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        ovl = get("OVL.BIN")
        options = dict(files=files, sizes=requirements(ovl, get("CART.BIN")),
                       romd=get("ROMD.BIN"), code=args.code.read_bytes(), table=programs(ovl),
                       lifetime=args.lifetime)
    def read(name):
        return (args.trial / name).read_bytes()
    if args.control:
        root, log = args.control
        report = pair(lambda name: (root/name).read_bytes(), read, [log, args.log],
                      args.origin, extend_window=args.extend_window, **options)
    else:
        report = single(read, args.log, 4100 if args.origin == 39600 else 4000, **options)
    print(json.dumps(report, indent=2))
