"""Freeze a stage 3 match bank on three controls and score passive recordings."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import struct
import sys

from compare import picture_changes, require, step_records
from drive_overlap import directory, overlap
from dual_partner import frequent
from granule_budget import packed_groups
from granule_plan import plan
from granule_profile import checked_tables, requests
from match_transfer import collect, digest, span, stage_prefix
from match_working_set import packed_support, working_set
from partner_preload import catalog
from sparse_replay import ENTRY, PREFIX, Reader, bank, check

CONTROLS = ((40, 3, 39600), (2, 3, 3948), (2, 0, 39600))
DIRECT = "8ca3ce9f0786c0fe174a492d313ec2b39003fe75ce28a75442e16a92dfad9d72"
PACKED = "ffe929a2544c35d2986b43033c01538dcbb01e6c4ab35c0f621895241d6a3549"
STAGE_DIRECT = "1b64d6761de063548653ac7f780520ca2111ba7edc5ff368ff4bc2fd28fce15d"
STAGE_PACKED = "b963bb0414d627daf9f419805af2944a0109e1fd9f20bb1863bcd98009ca6d66"
VARIANTS = {
    "targeted": (STAGE_DIRECT, STAGE_PACKED),
    "filter_only": (DIRECT, "722dbab8a64dadf12c129026047c4b91644b30714171c16112576ef6111822df"),
    "opening_run": ("0da55fea56b62094575fe211913d152f5ca5fb1705c8afdb71784548c88396a0",
                    "a0c596b8cb2d539f756f07bba088c34d4cd3d4864aeaec55f8cc7a6ee36b12eb"),
}


def stage_slots(direct, variant):
    """Repeat the measured exchanges without changing the original prediction."""
    require(variant in VARIANTS, "Unknown stage variant")
    if variant == "filter_only":
        return list(direct)
    remove, add = {1294, 26216}, {11100, 30287}
    if variant == "opening_run":
        # All nine opening keys must be consecutive before the reader starts.
        remove.update({8283, 9499, 24632, 25266, 46358, 46366, 53273, 55474, 59428})
        add.update(range(10188, 10197))
    require(remove.issubset(direct) and add.isdisjoint(direct), "Different direct slots")
    return sorted((set(direct)-remove) | add)


def prediction_layout(tables, selected, histories):
    pair = digest(tables[-1]), digest(sorted(selected))
    if len(histories) == 3 and pair == (DIRECT, PACKED):
        return "predicted"
    if len(histories) == 4:
        for name, expected in VARIANTS.items():
            if pair == expected:
                return name
    raise ValueError("Different prediction")


def run(read, partner, stage, origin):
    require(not read("store_bad.txt") and len(read("ram.bin")) == 41*65536
            and struct.unpack_from(">2H", read("ram0.bin"), 0x40d8) == (16, 56),
            "Wrong assists or incomplete recording")
    return collect(read, partner, stage, origin)


def savings(data, chosen, resident, pack):
    """Rank whole 2 KiB groups by packed bytes freed per new direct slot."""
    def size(keys):
        return sum(ENTRY.size + ((len(raw)+3) & ~3)
                   for _, _, raw in packed_groups(data, keys, pack))
    groups = defaultdict(set)
    for k in chosen:
        groups[k//32].add(k)
    ranked = []
    for keys in groups.values():
        add = keys-resident
        if add:
            gain = size(keys)-size(keys-add)
            ranked.append((-gain/len(add), min(add), add))
    return [add for _, _, add in sorted(ranked)]


def place(earlier, stage, data, histories, pack):
    resident = set(stage).union(*earlier)
    chosen = working_set(earlier+[stage], set(), histories)
    hot = frequent(histories, chosen, resident, 40, 294)
    mapped = {k//64 for k in hot | resident}
    for group in savings(data, chosen, resident, pack):
        pages = {k//64 for k in group}
        if len(hot | group) <= 314 and len(mapped | pages) <= 294:
            hot.update(group)
            mapped.update(pages)
    require(len(hot) == 314, "Incomplete stage substitution")
    direct = plan(earlier, stage, [(k*64, 1, 0) for k in sorted(hot)], 294)
    updated = earlier+[direct]
    # A crossing can still require both keys in the reader after promotion.
    selected = working_set(updated, set(), histories)
    require(set(direct)-resident == hot and set().union(*updated) >= resident,
            "Changed direct coverage")
    require(digest(direct) == DIRECT and digest(sorted(selected)) == PACKED,
            "Prediction changed")
    pages, used = bank(packed_groups(data, selected, pack), "shared", reserve_pages=21)
    return updated, selected, pages, used


def location(tables, selected):
    slots = {k: (i, j) for i, table in enumerate(tables) for j, k in enumerate(table)}

    def source(item):
        keys = span(item)
        if keys[0] in slots:
            i, j = slots[keys[0]]
            if slots.get(keys[-1]) == (i, j+len(keys)-1):
                return "direct"
        if selected.issuperset(keys):
            return "packed"
        return "split" if all(k in slots or k in selected for k in keys) else "absent"
    return source


def filter_stage(catalogue, histories):
    """Omit only whole samples unique to stage zero. Preserve all actual fills."""
    first, partner, other, fourth = histories
    seen, samples, fills, extra = other
    exclusive = set(catalogue[48])-set().union(*(t for i, t in catalogue.items() if i != 48))
    protected = {k for h in (first, partner, fourth) for item in h[1]+h[2] for k in span(item)}
    protected.update(k for item in fills for k in span(item))
    omit = exclusive-protected
    keep = [item for item in samples if not omit.issuperset(span(item))]
    remaining = {k for item in keep+fills for k in span(item)}
    filtered = (seen - (omit-remaining), keep, fills, extra)
    return [first, partner, filtered, fourth]


def unused_sectors(pages):
    """Count complete spare sectors in the two payload spans sent by the stage adapter."""
    require(len(pages) == 23 and pages[0][:4] == b"SG\0\5"
            and pages[0][6:8] == b"\0\x15", "Wrong reader shape")
    count = int.from_bytes(pages[0][4:6], "big")
    high = [0]*21
    high[0] = (PREFIX+ENTRY.size*count+3) & ~3
    require(high[0] <= 4096, "Oversized directory")
    for j in range(count):
        _, _, offset, n = ENTRY.unpack_from(pages[0], PREFIX+j*ENTRY.size)
        page, pos = divmod(4*offset, 4096)
        limit = 2048 if page == 20 else 4096
        end = pos+((n+3) & ~3)
        require(n and page < 21 and end <= limit, "Invalid packed extent")
        high[page] = max(high[page], end)
    # The 35th pool sector holds SH-2 code, the last half of page 20 is scratch.
    def tail(start, stop, sectors):
        used = max(((i-start)*4096+high[i] for i in range(start, stop) if high[i]), default=0)
        return sectors-(used+2047)//2048
    return dict(pool=tail(0, 17, 34), arena=tail(17, 21, 7))


def prepare(romg, data, controls, pack, library, *, fourth=None, variant=None):
    require(fourth is not None or variant is None, "A stage variant requires four inputs")
    tables = checked_tables(romg, (991, 194, 458, 880))
    runs = [run(read, *expected) for read, expected in zip(controls, CONTROLS, strict=True)]
    histories = [(r["keys"], r["samples"], r["fills"], {}) for r in runs]
    updated, selected, pages, used = place(tables[:-1], tables[-1], data, histories, lru_cache(None)(pack))
    if fourth is not None:
        # These exchanges are informed by the old trial's remaining requests.
        # Keep the fixed prediction and this retrospective experiment distinct.
        extra = run(fourth, 40, 3, 65000)
        runs.append(extra)
        histories.append((extra["keys"], extra["samples"], extra["fills"], {}))
        histories = filter_stage(catalog(romg)[0], histories)
        variant = "targeted" if variant is None else variant
        updated[-1] = stage_slots(updated[-1], variant)
        selected = working_set(updated, set(), histories)
        require(len(updated[-1]) == 484 and len({k//64 for t in updated for k in t}) == 294
                and prediction_layout(updated, selected, histories) == variant,
                "Different stage-specific prediction")
        pages, used = bank(packed_groups(data, selected, pack), "shared", reserve_pages=21)
    fallback, summary = packed_support(updated, selected, histories)
    reader = Reader(library, pages)
    for key in range(65536):
        check(reader, data, selected, key*64, 64, 0)
    for a, n in sorted(fallback):
        require(check(reader, data, selected, a, n, 0), "Missing training range")
    require(reader.get(min(selected)*64, 1, 1) is None, "Interrupt admitted")
    return (updated, selected, reader, runs), dict(direct=digest(updated[-1]), packed=digest(sorted(selected)),
                                                  keys=len(selected), bytes_used=used,
                                                  spare_sectors=unused_sectors(pages), **summary)


def stalls(misses, source, changes, begin, end):
    """Match answer windows to closed holds. The spans may include unrelated work."""
    intervals, waits = [], Counter()
    previous = 0
    for a, n, lo, hi in misses:
        require(previous <= lo <= hi, "Overlapping miss responses")
        previous = hi
        left, right = max(lo, begin), min(hi, end)
        if left < right:
            label = source((a, n))
            waits[label] += right-left
            intervals.append((left, right, label, (a, n)))
    holds = overlap(changes, intervals)
    held = Counter()
    for _, _, parts in holds:
        outside = parts.pop("outside_commands")
        held.update(parts)
        held["outside_eligible_misses"] += outside
    return dict(miss_fields=waits, closed_holds=len(holds), held_fields=held)


def score(model, read, origin, romg, data):
    require(origin in (39600, 65000), "Unexpected holdout")
    tables, selected, reader, runs = model
    target = run(read, 2, 3, origin)
    source = location(tables, selected)
    known = set().union(*(set(r["samples"]+r["fills"]) for r in runs))
    pairs = set(target["samples"]+target["fills"])
    for a, n in sorted(pairs):
        if source((a, n)) != "direct":
            require(check(reader, data, selected, a, n, 0) == (source((a, n)) == "packed"),
                    "Wrong reader result")
    fields = step_records(read("step.tsv"), 4000)[0]
    begin, end = fields[5], fields[-1]
    misses, rejected = requests(read, 4000, before=end, misses_only=True, intervals=True)
    require([(a, n) for a, n, _, _ in misses] == target["misses"], "Different miss sequence")
    edges = []
    changes = picture_changes(read("visible.bin"), begin, end, edges=edges)
    timing = stalls(misses, source, changes, begin, end)
    missing = {k for item in pairs for k in span(item)} - set().union(*tables) - selected
    directory_keys = catalog(romg)[0]
    partner = set(directory_keys[36]) | set(directory_keys[2])
    labels = set().union(*directory_keys.values())
    return dict(origin=origin, distinct=Counter(map(source, pairs)), new=Counter(map(source, pairs-known)),
                fills=Counter(map(source, target["fills"])), misses=Counter(map(source, target["misses"])),
                excluded=rejected, open_edges=edges, **timing, missing_keys=len(missing),
                missing_partner=len(missing & partner), unlisted=len(missing-labels))


def check_inline(read, origin):
    """Check consumption on the active route and the terminal event on the negative route."""
    from reader_coverage import INLINE, consumed
    from sparse_trial import LONG, consumers
    calls = read("sparse85.tsv")
    try:
        observed = read("inline106.tsv")
    except (KeyError, FileNotFoundError):
        observed = b""
    if origin == 39600:
        return consumed(calls, observed)
    require(origin == 65000 and not observed, "Unexpected inline trace")
    raw = read("consumer84.bin")
    consumers(raw, 4000)
    require(struct.unpack_from("<I", raw, 4)[0] == 1 and len(calls.splitlines()) > 1,
            "Incomplete negative control")
    require(all(r[7] != INLINE for r in struct.iter_unpack("<12I", raw))
            and all(len(row := line.split()) == 8 and int(row[6]) != INLINE
                    for line in calls.splitlines()[1:]),
            "Inline caller present on negative route")
    end = step_records(read("step.tsv"), 4000)[0][-1]
    last = struct.unpack_from("<12I", raw, len(raw)-48)
    require(last[0] == end and last[1] in (4000, 4001), "Missing terminal caller")
    if last[1] == 4000:
        require(last[2] == LONG and last[4:8] == (0, 3314494, 4, 100854004) and
                calls.splitlines()[-1].split() ==
                f"{end} 4000 hit 0 3581864 2 100856692 101352348".encode().split(),
                "Wrong final dispatch")
    return dict(exercised=False, records=len(raw)//48)


def diagnostic(model, original, candidate, origin, logs, files, program_table):
    """Report both streams even if their effect order differs. No acceptance decision."""
    from carry_trial import metrics, tiles
    from compare import GAME
    from effect_delays import effects
    from match_stalls import drive_report, scope, starts

    result = {}
    source = location(*model[:2])
    for name, raw, stream in zip(("control", "trial"), (original, candidate), logs, strict=True):
        read, boundary = scope(raw, origin)
        fields, rows = step_records(read("step.tsv"), 4000)
        events = effects(read, 4000)
        stats, programs = metrics(read, fields)
        disk = drive_report(read, stream, files, program_table)
        counts, _, missed, _ = tiles(read, fields[5], fields[160], fields[-1])
        stats.update(tiles=counts, boundary=boundary, by_file=disk["by_file"],
                     repeated=disk["repeated_data"], commands=disk["commands"])
        result[name] = stats
        if name == "control":
            baseline, calls, previous, old = rows, programs, events, missed
            continue
        require(all(a[k] == b[k] for a, b in zip(baseline, rows, strict=True) for k in GAME)
                and calls == programs, "Different gameplay or program order")
        result.update(starts=starts(previous, events), extra_tiles=sum((missed-old).values()),
                      fewer_tiles=sum((old-missed).values()))
        result["order_changes"] = [i for i, (a, b) in enumerate(zip(previous, events, strict=True))
                                   if (a["clip"], a["occurrence"]) != (b["clip"], b["occurrence"])]
        spans, _ = requests(read, 4000, before=fields[-1], misses_only=True, intervals=True)
        activated = int(read("sparse85.tsv").splitlines()[0].split()[0])
        result["remaining"] = []
        for cmd in disk["data_reads"]:
            candidates = [(a, n) for a, n, lo, hi in spans
                          if lo <= cmd["start"] and hi >= cmd["stop"]-1]
            require(len(candidates) == 1, "Unresolved data command")
            pair = candidates[0]
            result["remaining"].append(dict(update=cmd["update"], active=cmd["start"] >= activated,
                                             request=pair, storage=source(pair)))
    return result


def paired(model, romg, data, library, pack, original, candidate, origin, logs, files, program_table,
           *, stage_effects=False, pin_623=False, opening_tiles=False):
    from match_stalls import drive_report, scope
    from partner_preload import compare_partner, verify
    from sparse_front_replay import replay
    from stage_transfer import report

    require(origin in (39600, 65000) and len(logs) == 2, "Different prediction run")
    before, left = scope(original, origin)
    after, right = scope(candidate, origin)
    tables, selected, _, _ = model
    layout = prediction_layout(tables, selected, model[3])
    require(not pin_623 or stage_effects, "Pin requires stage effects")
    require(not opening_tiles or pin_623, "Opening tiles require stage pin")
    if stage_effects:
        require(layout == "opening_run", "Stage effects require the opening run")
        layout = "stage_pin" if pin_623 else "stage_effects"
        if opening_tiles:
            layout = "stage_tiles"
    recorded = verify(romg, data, None, after, 4000, combined_stage=tables[-1], prediction=layout)
    stage = report(after, logs[1], layout=layout)
    dispatch = replay(after, 4000, data, selected, packed_groups(data, selected, pack), library,
                      wide=True, verify_front=True, shared=True, reserve_pages=21)
    comparison = compare_partner(before, after, recorded, direct=True, origin=origin, prediction=layout)
    for name, read, stream in zip(("control", "trial"), (before, after), logs, strict=True):
        row = comparison[name]
        disk = drive_report(read, stream, files, program_table)
        require(row["held_fields_30"] == disk["holds"]["held"], "Hold totals disagree")
        row["drive"] = disk
    return dict(boundaries=[left, right], registration=recorded, delivery=stage,
                dispatch=dispatch, comparison=comparison)


def expanded(path):
    return lambda name: (path/name).read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("controls", type=Path, nargs=3)
    parser.add_argument("--fourth", type=Path, help="retrospective stage 3, partner 40 input 65000")
    parser.add_argument("--variant", choices=sorted(VARIANTS), help="direct placement with --fourth")
    parser.add_argument("--stage-effects", type=Path, metavar="STUB", help="verify bundled effects with opening_run")
    parser.add_argument("--pin-623", action="store_true", help="also keep 623 above the reduced sound ring")
    parser.add_argument("--opening-tiles", type=Path, metavar="STUB", help="verify the temporary tile callback")
    parser.add_argument("--score", type=Path)
    parser.add_argument("--origin", type=int, choices=(39600, 65000))
    parser.add_argument("--extra-step", action="store_true")
    parser.add_argument("--trial", type=Path)
    parser.add_argument("--inline", action="store_true", help="verify the four-byte consumer experiment")
    parser.add_argument("--logs", type=Path, nargs=2, metavar=("PASSIVE", "TRIAL"))
    args = parser.parse_args()
    if args.variant and not args.fourth:
        parser.error("--variant requires --fourth")
    if args.stage_effects and args.variant != "opening_run":
        parser.error("--stage-effects requires --variant opening_run")
    if args.pin_623 and not args.stage_effects:
        parser.error("--pin-623 requires --stage-effects")
    if args.opening_tiles and not args.pin_623:
        parser.error("--opening-tiles requires --pin-623")
    if bool(args.score) != bool(args.origin) or (args.extra_step and not args.score):
        parser.error("Supply --score and --origin together for a holdout")
    if bool(args.trial) != bool(args.logs) or (args.trial and not args.score):
        parser.error("--trial requires --score, --origin and both --logs")
    if (args.inline and not args.trial) or (args.fourth and args.trial and not args.inline):
        parser.error("Use --inline for the stage-filtered trial or the inline-only comparison")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
    from romd_blk import pack

    with args.image.open("rb") as image:
        files = directory(image)

        def get(name):
            (a, b), = [(a, b) for a, b, f in files if f == name]
            image.seek(2048*(a-150))
            return image.read(2048*(b-a))

        romg, data = get("ROMG.BIN"), get("ROMD.BIN")
        tiles = None
        if args.opening_tiles:
            from opening_tiles import inputs
            tiles = inputs(get, args.opening_tiles.read_bytes())
        if args.stage_effects:
            sound = get("SND06.BIN")
            pin = get("SND12.BIN") if args.pin_623 else None
        if args.trial:
            from slot_pressure import directory as programs
            table = programs(get("OVL.BIN"))
    model, summary = prepare(romg, data, list(map(expanded, args.controls)), pack, args.library.resolve(),
                             fourth=expanded(args.fourth) if args.fourth else None, variant=args.variant)
    print(json.dumps(summary), flush=True)
    if args.stage_effects:
        from stage_effects import rebuild
        print(json.dumps(rebuild(romg, data, model, pack, args.library.resolve().with_name("module.bin").read_bytes(),
                                 args.stage_effects.read_bytes(), sound, pin, tiles=tiles)), flush=True)
    if args.score:
        read = expanded(args.score)
        if args.extra_step:
            read = stage_prefix(read)
        print(json.dumps(dict(extra_same_field=args.extra_step, **score(model, read, args.origin, romg, data))))
        if args.trial:
            streams = [p.read_text(encoding="ascii").splitlines() for p in args.logs]
            if args.inline:
                print(json.dumps(check_inline(expanded(args.trial), args.origin)), flush=True)
            print(json.dumps(diagnostic(model, expanded(args.score), expanded(args.trial),
                                        args.origin, streams, files, table)), flush=True)
            print(json.dumps(paired(model, romg, data, args.library.resolve(), pack, expanded(args.score),
                                    expanded(args.trial), args.origin, streams, files, table,
                                    stage_effects=bool(args.stage_effects), pin_623=args.pin_623,
                                    opening_tiles=bool(args.opening_tiles))))
