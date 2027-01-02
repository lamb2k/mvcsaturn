"""Predict the fourth matchup from a partner change and a stage change."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from compare import require, step_records
from drive_overlap import directory
from granule_profile import requests
from match_reads import matched_trace
from partner_preload import catalog, check_origin, cold


def stage_prefix(read):
    """Diagnostic only. Preserve the original capture and all non-step records."""
    raw = read("step.tsv")
    fields, _ = step_records(raw, 4001)
    require(fields[-1] == fields[-2] and len(read("ram.bin")) == 41*65536
            and not read("store_bad.txt"), "Unexpected final update or incomplete samples")
    require(all(int(row.split()[1]) <= 4000 for row in read("gran67.tsv").splitlines()),
            "Additional game-data events")
    prefix = b"".join(raw.splitlines(keepends=True)[:-1])
    return lambda name: prefix if name == "step.tsv" else read(name)


def collect(read, partner, stage, origin=3948):
    fields, rows = step_records(read("step.tsv"), 4000)
    check_origin(rows, origin)
    lineup = dict(roster=[18, 36, 38, partner], stage=stage)
    keys, samples, fills, _ = matched_trace(read, 4000, lineup)
    entries = [tuple(map(int, r[3:7])) for line in read("gran67.tsv").splitlines()
               if (r := line.split())[2] == b"enter" and int(r[4]) == 0]
    require([(entry, size, top) for entry, _, size, top in entries] ==
            [(63, 159, 10560), (18, 413, 37888), (38, 2761, 220160),
             (48, 534, 255424) if stage == 0 else (51, 484, 252160)], "Different preload")
    misses, exclusions = requests(read, 4000, before=fields[4000], misses_only=True)
    return dict(keys=keys, samples=samples, fills=fills,
                misses=[(a, n) for a, n, _ in misses], exclusions=exclusions)


def span(item):
    address, n = item
    require(0 < n <= 64 and 0 <= address <= 4194304-n, "Bad read")
    return tuple(range(address//64, (address+n+63)//64))


def predict(original, partner, stage):
    """Transfer the new partner's demand and the additional stage demand."""
    def counts(run):
        return Counter(span(item) for item in run)
    old, new, other = map(counts, (original, partner, stage))
    return new + (other - old)


def select(earlier, stage, proposal, capacity, limit=320):
    """Append whole requests, preserving every original run and its page index."""
    resident = set(stage).union(*earlier)
    pages = {k//64 for k in resident}
    require(len(pages) <= limit, "Too many existing pages")
    chosen = set()
    for group, _ in sorted(proposal.items(), key=lambda x: (-x[1]/len(x[0]), x[0])):
        if 0x5500 in group or not resident.isdisjoint(group):
            continue
        extra = set(group) - chosen
        needed = {k//64 for k in extra}
        if len(chosen)+len(extra) <= capacity and len(pages | needed) <= limit:
            pages.update(needed)
            chosen.update(extra)
    return sorted(chosen)


def design(tables, controls, limit=305):
    # No target data in this function. Keep input order explicit.
    a, b, c = controls
    earlier = [tables[i] for i in (63, 18, 38)]
    candidates = predict(a["misses"], b["misses"], c["misses"])
    # Ties between equally frequent misses favour repeated fills.
    frequency = predict(a["fills"], b["fills"], c["fills"])
    weight = 1 + sum(frequency.values())
    scores = Counter({k: weight*candidates[k]+frequency[k] for k in candidates.keys() | frequency.keys()})
    return {budget: select(earlier, tables[48], scores, budget, limit) for budget in (24, 210)}


def digest(keys):
    return hashlib.sha256(struct.pack(f">{len(keys)}H", *keys)).hexdigest()


def overlap(controls, target, kind):
    """How often did the same complete range occur in each control?"""
    def items(run):
        return run[kind] if kind == "keys" else map(span, run[kind])

    sets = [set(items(run)) for run in controls]
    return Counter("".join("1" if key in s else "0" for s in sets) for key in items(target))


def coverage(target, chosen):
    keys = set(chosen)

    def covered(stream):
        return sum(keys.issuperset(span(item)) for item in stream)

    return {kind: [covered(target[kind]), len(target[kind])] for kind in ("samples", "fills", "misses")}


def live_pages(tables, keys, events):
    """Include pages allocated by fills before the final registration."""
    pages = {k//64 for t in (63, 18, 38) for k in tables[t]} | {k//64 for k in keys}
    last = None
    for line in events.splitlines():
        row = line.split()
        if row[2] == b"fill":
            pages.add(int(row[3]))
        if row[2] == b"enter" and int(row[3]) == 48:
            _, offset, size, top, _ = map(int, row[3:])
            require(size == len(keys) and top == 220160+((8+2*size+63) & ~63)+64*size,
                    "Different stage reservation")
            if offset+384 >= size:
                last = int(row[0])
                break
    require(last is not None and len(pages) <= 320, "Incomplete or over-budget registration")
    return len(pages), last


def verify(read, tables, data, chosen):
    """Rebuild the exact in-memory stage block and check all returned pointers."""
    from granule_budget import unit
    from granule_report import check_reads
    from partner_preload import loader_sum
    keys = sorted(set(tables[48]) | set(chosen))
    require(len(chosen) in (24, 210) and len(keys) == 534+len(chosen), "Wrong stage layout")
    head = (8+2*len(keys)+63) & ~63
    length = head+64*len(keys)
    require(length % 2048 == 0 and 220160+length <= 278528, "Stage exceeds arena")
    block = bytearray(length)
    struct.pack_into(f">HHI{len(keys)}H", block, 0, len(keys), 0, head, *keys)
    block[head:] = b"".join(unit(data, k) for k in keys)
    fields, _ = step_records(read("step.tsv"), 4000)
    log = [line.split() for line in read("ldchk.tsv").splitlines()]
    require(all(len(row) == 9 and row[7] == b"same" for row in log), "Unverified read")
    loads = [r for r in log if r[3] == b"ROMG.BIN" and int(r[0]) >= fields[0]]
    require([int(row[4]) for row in loads] == [991, 194, 458, 835], "Unexpected load order")
    stage = loads[-1]
    require(tuple(map(int, stage[5:7])) == (length//2048, length)
            and int(stage[8], 16) == int(loader_sum(block), 16), "Different stage data")
    pages, last = live_pages(tables, keys, read("gran67.tsv"))
    count = 3333+len(keys)
    field, step, total, checked, lost, wrong, registered = map(int, read("map68.tsv").split())
    require(int(stage[0]) <= last <= field < fields[1] and step == 1 and total == checked == count
            and not lost and not wrong and registered == pages,
            "Incomplete stage registration")
    return dict(pages=registered, registered=count, at=field, sector_count=length//2048,
                **check_reads(read("reads68.tsv"), keys, tables[48], 4000, stage_head=head))


def paired(before, after, logs, files):
    """Measure a matched run where the new mappings bypass some cache calls."""
    from compare import measure
    from effect_delays import changes, effects
    from fight_budget import measure as drive
    from park_check import music
    from preload_tiles import compare_tiles
    from sparse_trial import counters, underruns

    require(before("ram0.bin") == after("ram0.bin") and len(before("ram0.bin")) == 65536,
            "Different opening RAM")
    left, right = before("ram.bin"), after("ram.bin")
    require(len(left) == len(right) == 41*65536 and
            all(left[i:i+4096] == right[i:i+4096] for i in range(0x3000, len(left), 65536)),
            "Different fighter RAM")
    result = {"tiles": compare_tiles(before, after, 4000)}
    sets = []
    for name, read, path in zip(("passive", "trial"), (before, after), logs, strict=True):
        require(not read("store_bad.txt"), "Store failures")
        rows, loads, programs, _, info = measure(read, 4000, report_edges=True)
        first, start, stop = [int(rows[i][1]) for i in (0, 5, 4000)]
        prefix = [line for line in read("ldchk.tsv").splitlines() if int(line.split()[0]) < first]
        voices = effects(read, 4000)
        if name == "passive":
            opening, order, requests_before = prefix, [key for key, _, _ in programs], voices
        else:
            require(prefix == opening, "Different selection loads")
            require(order == [key for key, _, _ in programs], "Program request order changed")
            changes(requests_before, voices)
        counts = Counter(key for key, hit, active in loads if active and not hit)
        sets.append(counts)
        with path.open() as log:
            disk = drive(read, log, files, 4000, 5, {})
        info.update(total_fields=stop-first, commands=disk["commands"], by_type=disk["by_file_type"],
                    full_piece_misses=sum(n for key, n in counts.items() if key[2] == 4160),
                    meter=counters(read("visible.bin"), start, stop),
                    first_music=music(read, first)-first,
                    underruns=underruns(read("snd.tsv"), first, stop),
                    missing=[(e["clip"], e["occurrence"]) for e in voices if e["delay"] is None])
        result[name] = info
    a, b = sets
    result.update(removed_misses=sum((a-b).values()), new_misses=sum((b-a).values()))
    result["diagnostic_open_hold"] = any(max(result[k]["open_edges"]) >= 30
                                         for k in ("passive", "trial"))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("controls", nargs=3, type=Path, metavar="DIR")
    parser.add_argument("--score", type=Path)
    parser.add_argument("--extra-stage-step", action="store_true",
                        help="diagnostic prefix for one extra same-field step in control three")
    parser.add_argument("--extra-trial-step", action="store_true",
                        help="diagnostic prefix for one extra same-field step in the test")
    parser.add_argument("--limit", type=int, choices=range(293, 321), default=305,
                        help="cold page limit, before demand fills (320 reproduces the rejected plan)")
    parser.add_argument("--origin", type=int, choices=(3948, 39600), default=3948)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--budget", type=int, choices=(24, 210))
    parser.add_argument("--drives", nargs=2, type=Path, metavar=("PASSIVE", "TRIAL"),
                        help="also check matched gameplay and compare full drive logs")
    args = parser.parse_args()
    if bool(args.verify) != bool(args.budget):
        parser.error("--verify and --budget go together")
    if args.extra_trial_step and not args.verify:
        parser.error("--extra-trial-step requires --verify")
    if args.drives and not (args.score and args.verify):
        parser.error("--drives requires --score and --verify")
    with args.image.open("rb") as iso:
        files = directory(iso)
        (a, b), = [(a, b) for a, b, name in files if name == "ROMG.BIN"]
        iso.seek((a-150)*2048)
        tables, lengths = catalog(iso.read((b-a)*2048))
        if args.verify:
            (a, b), = [(a, b) for a, b, name in files if name == "ROMD.BIN"]
            iso.seek((a-150)*2048)
            data = iso.read((b-a)*2048)
    base = cold(tables, lengths, [18, 36, 38, 2], 0)
    require(base["loaded"] == [63, 18, 38, 48] and base["pages"] == 293, "Wrong tables")
    controls = []
    for p, (partner, stage) in zip(args.controls, ((40, 3), (2, 3), (40, 0))):
        def control(name):
            return (p/name).read_bytes()
        source = stage_prefix(control) if args.extra_stage_step and stage == 0 else control
        controls.append(collect(source, partner, stage))
    if args.extra_stage_step:
        print("Diagnostic only. Third control has an extra update at the final field.")
    plans = design(tables, controls, args.limit)
    summary = {n: dict(count=len(keys), sha256=digest(keys)) for n, keys in plans.items()}
    print(json.dumps(summary), flush=True)
    if args.score:
        target = collect(lambda f: (args.score/f).read_bytes(), 2, 0, args.origin)
        print(json.dumps({k: overlap(controls, target, k) for k in ("keys", "fills", "misses")}))
        print(json.dumps({n: coverage(target, keys) for n, keys in plans.items()}))
    if args.verify:
        def trial(name):
            return (args.verify/name).read_bytes()
        read = stage_prefix(trial) if args.extra_trial_step else trial
        if args.extra_trial_step:
            print("Diagnostic only. Test has an extra update at the final field.")
        check_origin(step_records(read("step.tsv"), 4000)[1], args.origin)
        matched_trace(read, 4000, base)
        print(json.dumps(verify(read, tables, data, plans[args.budget])))
        if args.drives:
            print(json.dumps(paired(lambda f: (args.score/f).read_bytes(), read, args.drives, files)))
