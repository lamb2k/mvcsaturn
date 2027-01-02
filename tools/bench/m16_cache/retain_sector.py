"""Select packed sectors to keep from earlier reads in one Trial 4 matchup."""
from collections import Counter
import hashlib
import struct

from action_preload import layout, screen
from clusters import PACKED_PUT
from compare import LOAD, RECORD, picture_changes, require, step_records
from holds import packed_reads
from slot_pressure import BASES

ORIGINS = (35000, 8240, 17100)
PADS17100 = "4d90f05ddb594ffd374c50ef412ae8f3fd5b8a4c0f1719955167265fbc91d88a"
SLOTS = layout(3, blocks=True)[:2]


def span(tag):
    return 8 + 256 * (((tag >> 12) & 7) + 1)


def observe(read, sizes, origin, *, after_music=False):
    from partner_preload import check_origin
    steps = read("step.tsv")
    last = len(steps.splitlines()) - 2
    require(last in (4000, 4100), "Unexpected recording length")
    fields, rows = step_records(steps, last)
    if origin == 17100:
        pad = " ".join(row[9] for row in rows[:4001])
        require(hashlib.sha256(pad.encode("ascii")).hexdigest() == PADS17100, "Wrong input")
    else:
        check_origin(rows[:4001], origin)
    ram = read("ram0.bin")
    require(len(ram) == 65536 and struct.unpack_from(">4H", ram, 0x40b0) == (18, 36, 38, 40)
            and ram[0x4113] == 3, "Different matchup")
    lifetime = screen(read("keep.tsv"), sizes, 3, blocks=True)
    require(not set(lifetime["first_conflict"]).intersection((0, 1)), "Slot conflict")
    data = read("ranks.bin")
    from park_check import music
    start = music(read, fields[0]) if after_music else fields[0]
    calls = packed_reads(data, read("ldchk.tsv"), fields[0], fields[4000])
    changes = picture_changes(read("visible.bin"), fields[5], fields[4000])
    gaps = [(a, b) for a, b in zip(changes, changes[1:]) if b-a >= 30]
    sources, misses, held = {}, Counter(), Counter()
    for pos in range(0, len(data), 2*RECORD):
        _, field, _, op, tag, _, _, _, _, caller = struct.unpack_from(">10I", data, pos)
        if start <= field < fields[4000] and op != LOAD and caller == PACKED_PUT:
            key = (tag & 4095) - 1
            require(0 <= key < 3840 and 0 < tag <= 65535, "Bad packed key")
            sources.setdefault(key, (field, tag))
    for q in calls:
        k = q["key"]
        if (fields[5] <= q["lookup"] <= q["done"] < fields[4000] and k in sources
                and sources[k][0] < q["lookup"]):
            misses[k] += 1
            if any(a < q["done"] <= b for a, b in gaps):
                held[k] += 1
    return sources, misses, held


def choose(samples):
    require(len(samples) == len(ORIGINS), "Expected three training inputs")
    votes, totals, holds = Counter(), Counter(), Counter()
    for _, misses, held in samples:
        votes.update(misses.keys())
        totals.update(misses)
        holds.update(held)
    def rank(k):
        return -votes[k], -holds[k], -totals[k], k
    free = [n*2048 for _, _, n in SLOTS]
    plan = {}
    for k in sorted(votes, key=rank):
        if votes[k] < 2:
            break
        tags = {s[k][1] for s, _, _ in samples if k in s}
        if len(tags) != 1:
            continue
        tag, = tags
        require((tag & 4095) == k+1 and 0 < tag <= 65535, "Wrong training tag")
        for j, (index, start, length) in enumerate(SLOTS):
            if span(tag) <= free[j]:
                plan[k] = (tag, BASES[index]+start+length*2048-free[j], index)
                free[j] -= span(tag)
                break
    return plan


def check_answers(data, answers, romd):
    """Verify each returned byte, including normal hits and cross-sector reads."""
    pos = hits = 0
    for at in range(0, len(data), 2*RECORD):
        index, _, _, op, key, off, n, dest, _, _ = struct.unpack_from(">10I", data, at)
        if op != LOAD or not struct.unpack_from(">I", data, at+RECORD+32)[0]:
            continue
        require(pos+16+n <= len(answers) and 0 < n <= 6144, "Truncated hit")
        require(struct.unpack_from(">4I", answers, pos) == (index, key, dest & 0x7ffffff, n),
                "Mismatched hit")
        begin = key*2048+off
        require(off < 2048 and begin+n <= 3840*2048 and
                answers[pos+16:pos+16+n] == romd[begin:begin+n], "Different hit bytes")
        hits += 1
        pos += 16+n
    require(pos == len(answers), "Unexpected extra hit")
    return hits


def check_events(data, log, plan, *, start=0):
    """Check every eligible transfer, including selections that were already hits."""
    pending = iter(log.splitlines())
    served, saved, passed = [], set(), 0
    for at in range(0, len(data), 2*RECORD):
        index, t, _, op, arg, x, n, d, _, caller = struct.unpack_from(">10I", data, at)
        if t < start:
            continue
        _, field, step, _, _, _, _, _, result, _ = struct.unpack_from(">10I", data, at+RECORD)
        key = arg if op == LOAD else (arg & 4095)-1
        if key not in plan:
            continue
        tag, address, _ = plan[key]
        if op == LOAD:
            if key not in saved or not 0 < n <= 2048-x:
                continue
            require(result == 1, "Retained answer missing")
            param, dest = (x << 16) | n, d
        else:
            if caller != PACKED_PUT or key in saved or arg != tag:
                continue
            param, dest = x, 0
        parts = next(pending, b"").split()
        require(len(parts) == 9 and list(map(int, parts[1:])) ==
                [field, step, index, key, tag, address, param, dest], "Incorrect retention event")
        if op == LOAD:
            require(parts[0] in (b"pass", b"hit"), "Expected pass or hit")
            if parts[0] == b"hit":
                served.append((step-1, key, x, n))
            else:
                passed += 1
        else:
            require(parts[0] == b"save", "Expected save")
            saved.add(key)
    require(next(pending, None) is None, "Extra retention event")
    return dict(saved=sorted(saved), served=served, passed=passed)


def compare_trial(control, trial, logs, files, table, sizes, romd, plan, origin, *, after_music=False):
    from burst_retention import compare
    from opening_programs import requests as programs
    require(origin in (3948, 23000, 30200, 8240, 35000), "Unexpected recording")
    for read in (control, trial):
        lifetime = screen(read("keep.tsv"), sizes, 3, blocks=True)
        require(not set(lifetime["first_conflict"]).intersection((0, 1)), "Slot conflict")
    start = 0
    if after_music:
        from park_check import music
        fields, _ = step_records(control("step.tsv"), 4000)
        start = music(control, fields[0])
        require(start == music(trial, fields[0]), "Different first music")
        for name in ("ldchk.tsv", "snd.tsv"):
            def prefix(read):
                return [line for line in read(name).splitlines()
                        if line.split()[0].isdigit() and int(line.split()[0]) < start]
            require(prefix(control) and prefix(control) == prefix(trial), "Opening changed")
    def audit(read, keep, transfers, table, fields, log):
        evidence = check_events(read("ranks.bin"), read("retain193.tsv"), plan, start=start)
        return programs(keep, transfers, table), evidence
    result = compare(control, trial, logs, files, table, None, origin, 5, package_audit=audit)
    for name, read in (("control", control), ("trial", trial)):
        result[name]["checked_hits"] = check_answers(read("ranks.bin"), read("verifiedHits.bin"), romd)
    return result


def main():
    import argparse
    import json
    from pathlib import Path
    from action_preload import requirements
    from drive_overlap import directory
    from slot_pressure import directory as programs
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--pairs", action="store_true", help="Account for later neighbour hits")
    parser.add_argument("--after-music", action="store_true", help="Start at first music key-on")
    parser.add_argument("--train", nargs=3, required=True, type=Path,
                        metavar=("DIR35000", "DIR8240", "DIR17100"))
    parser.add_argument("--control", type=Path)
    parser.add_argument("--trial", type=Path)
    parser.add_argument("--logs", nargs=2, type=Path)
    parser.add_argument("--origin", type=int, choices=(3948, 23000, 30200, 8240, 35000))
    args = parser.parse_args()
    with args.image.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        ovl = get("OVL.BIN")
        sizes = requirements(ovl, get("CART.BIN"))
        romd = get("ROMD.BIN")
    def reader(path):
        return lambda name: (path/name).read_bytes()
    samples = [observe(reader(path), sizes, origin, after_music=args.after_music)
               for path, origin in zip(args.train, ORIGINS, strict=True)]
    plan = choose(samples)
    from retain_pairs import costs, optimize, history
    if args.pairs:
        plan = optimize([history(reader(p), args.after_music) for p in args.train], plan)
    report = dict(plan=plan, bytes_by_slot=[
        sum(span(tag) for tag, _, slot in plan.values() if slot == j) for j in (0, 1)])
    pairing = (args.control, args.trial, args.logs, args.origin)
    if any(pairing):
        if not all(pairing):
            parser.error("Pairing needs --control, --trial, --logs and --origin")
        _, missed, held = observe(reader(args.control), sizes, args.origin, after_music=args.after_music)
        report.update(eligible=sum(missed[k] for k in plan), held=sum(held[k] for k in plan))
        seq = history(reader(args.control), args.after_music)
        report["omissions"], report["exposures"] = costs(seq, plan)
        report["comparison"] = compare_trial(reader(args.control), reader(args.trial), args.logs,
                                             files, programs(ovl), sizes, romd, plan, args.origin,
                                             after_music=args.after_music)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
