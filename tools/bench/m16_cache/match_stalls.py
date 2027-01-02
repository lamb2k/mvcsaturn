"""Check a combined matchup preload, including the drive time left in picture holds."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import struct
import sys

from compare import picture_changes, require, step_records
from drive_overlap import commands, directory, overlap
from dual_partner import direct, verify_ownership
from effect_delays import effects
from fight_budget import measure
from granule_budget import packed_groups
from granule_profile import checked_tables
from match_reads import matched_trace
from partner_preload import catalog, check_origin, compare_partner, verify
from reader_coverage import audit, consumed, inactive_inline
from recurring_fills import check_training
from retain_trial import fight_window
from slot_pressure import directory as program_table
from sparse_front_replay import replay
from sparse_replay import select
from stage_transfer import report as delivery


def program_window(raw, end):
    # Keep the return of a request started just before the final refresh.
    # Do not include new requests issued by the next update on that refresh.
    lines = raw.splitlines(keepends=True)
    cutoff = len(lines)
    returning = 0
    for i, line in enumerate(lines):
        row = line.split(b"\t")
        require(len(row) == 20, "Invalid program snapshot")
        field, step = map(int, row[:2])
        if step > 4000:
            require(field == end and step == 4001, "Unexpected program tail")
            cutoff = min(cutoff, i)
        else:
            require(i < cutoff and field <= end, "Disordered program trace")
            if field == end:
                require(step == 4000 and row[2] in (b"load", b"group") and row[3] == b"1",
                        "New request on the terminal field")
                returning += 1
    return b"".join(lines[:cutoff]), len(lines)-cutoff, returning


def scope(read, origin):
    read, extra = fight_window(read)
    fields, rows = step_records(read("step.tsv"), 4000)
    check_origin(rows, origin)
    require(not read("store_bad.txt"), "Failed program store")
    kept, tail, returns = program_window(read("keep.tsv"), fields[-1])
    return (lambda name: kept if name == "keep.tsv" else read(name)), dict(
        extra_same_field=extra, excluded_program_rows=tail, terminal_returns=returns)


def sound_mode(checks):
    third = [e["update"] for e in checks if e["clip"] == 611]
    return "unused" if not third else "later" if min(third) >= 600 else "opening"


def starts(previous, trial):
    def played(events):
        return {(e["clip"], e["occurrence"]) for e in events if e["delay"] is not None}
    a, b = played(previous), played(trial)
    return dict(lost=sorted(a-b), restored=sorted(b-a))


def peak_window(raw, fields, worst):
    """Locate the first MAX reading and the previous change of meter.last_shown."""
    stream = raw.replace(b"\r\n", b"\n")
    require(len(stream) % 72 == 0 and stream.replace(b"\n", b"\r\n") == raw,
            "Damaged meter record")
    rows = list(struct.iter_unpack("<18I", stream))[fields[0]-1:fields[-1]]
    require(len(rows) == fields[-1]-fields[0]+1 and rows[0][6] < worst == rows[-1][6],
            "Missing peak")
    opening = result = None
    for previous, row in zip(rows, rows[1:]):
        require(previous[0]+1 == row[0] and previous[6] <= row[6], "Meter discontinuity")
        changed = row[8] != previous[8]
        if row[6] == worst and result is None:
            require(opening is not None and changed and row[9] == 0 and
                    previous[9]+row[3]-previous[3] == worst, "Unresolved peak")
            result = dict(value=worst, previous_change=opening, recorded=row[0],
                          start_update=bisect_right(fields, opening)-1,
                          end_update=bisect_right(fields, row[0])-1)
        if changed:
            opening = row[0]
    require(rows[0][0] == fields[0] and result, "Unresolved meter window")
    return result


def pressure(fields, holds):
    totals = Counter()
    clusters = []
    for a, b, parts in holds:
        require(sum(parts.values()) == b-a and b-a >= 30, "Invalid held fields")
        totals.update(parts)
        clusters.append(dict(update=bisect_right(fields, a)-1, fields=b-a, overlap=parts))
    clusters.sort(key=lambda row: -row["fields"])
    return dict(held=sum(totals.values()), by_type=totals, longest=clusters[:5])


def programs(intervals, holds, fields, base, table):
    """Track complete program reads, including reads outside the long holds."""
    history = []
    for start, end, label, (fad, sectors) in intervals:
        if not label.endswith("_program") or start >= fields[-1] or (
                start < fields[5] and end <= fields[5]):
            continue
        require(label in ("first_program", "repeat_program") and fad-base in table,
                "Partial or unknown program read")
        group, expected = table[fad-base]
        require(sectors == expected, "Different program length")
        held = sum(max(0, min(end, b)-max(start, a)) for a, b, _ in holds)
        history.append(dict(group=group, update=bisect_right(fields, start)-1,
                            duration=end-start, held=held, repeat=label == "repeat_program"))
    require(sum(e["held"] for e in history) ==
            sum(n for _, _, parts in holds for k, n in parts.items() if k.endswith("_program")),
            "Program coverage mismatch")
    return history


def data_reads(intervals, fields, base):
    """Report every ROMD command touching the fight, even a cut or a carry-in."""
    rows = []
    for start, stop, kind, (fad, sectors) in intervals:
        if not kind.endswith("_data") or start >= fields[-1] or (
                start < fields[5] and stop <= fields[5]):
            continue
        rows.append(dict(start=start, stop=stop, update=bisect_right(fields, start)-1,
                         kind=kind, sector=fad-base, count=sectors))
    return rows


def display_gaps(frames, intervals, begin, end):
    """Separate closed display gaps from the live meter and both open edges."""
    bins = {name: dict(count=0, fields=0, drive=0)
            for name in ("1-2", "3-9", "10-29", "30+")}
    for left, right in zip(frames, frames[1:]):
        size = right-left
        row = bins["1-2" if size < 3 else "3-9" if size < 10 else "10-29" if size < 30 else "30+"]
        row["count"] += 1
        row["fields"] += size
        row["drive"] += sum(max(0, min(right, b)-max(left, a)) for a, b, *_ in intervals)
    return dict(bins=bins, opening=frames[0]-begin, trailing=end-frames[-1])


def windows(fields, intervals):
    for k in range(500, 4000, 10):
        left, right = fields[k], fields[k+10]
        kinds = {label.split("_", 1)[1] for a, b, label, _ in intervals
                 if a < right and (b > left or a == left)}
        yield right-left, kinds


def paired_windows(control, trial):
    """A window is quiet only if neither run had drive activity in those updates."""
    result = {name: dict(windows=0, control=0, trial=0) for name in ("idle", "audio", "other")}
    for (a, x), (b, y) in zip(control, trial, strict=True):
        kinds = x | y
        row = result["idle" if not kinds else "audio" if kinds <= {"music", "effects"} else "other"]
        row["windows"] += 1
        row["control"] += a
        row["trial"] += b
    return result


def opening_picks(raw):
    # The picker numbers calls from 1. The drive report numbers updates from 0.
    rows = []
    for line in raw.splitlines():
        row = line.split()
        require(len(row) >= 28 and row[2] == b"pick", "Malformed picker log")
        if 16 <= int(row[1]) <= 45:
            rows.append(row)
    require(len(rows)%2 == 0, "Incomplete opening picks")
    picks = []
    for entry, exit_row in zip(rows[::2], rows[1::2]):
        require(entry[3] == b"0" and exit_row[3] == b"1" and entry[1:3] == exit_row[1:3]
                and entry[4] == exit_row[4] and entry[16:28] == exit_row[16:28],
                "Unpaired opening pick")
        picks.append((int(entry[1])-1, int(entry[4]), int(exit_row[7]), entry[16:28]))
    return picks


def opening_reuse(raw, events):
    """Check a possible earlier eviction of 89 instead of 234, on unchanged traces."""
    picks = opening_picks(raw)
    cart = [(j, u, g, s) for j, (u, g, s, _) in enumerate(picks) if 4 <= s < 12]
    if [(u, g, s) for _, u, g, s in cart] != [(15, 95, 5), (15, 58, 8), (44, 234, 11)]:
        return None
    first, last = cart[1][0], cart[2][0]
    at_risk = picks[first][3]
    slots = [tuple(map(int, item.split(b":"))) for item in at_risk]
    require(all(len(v) == 4 for v in slots), "Malformed slot state")
    if (slots[8][0:2] != (234, 41512960) or slots[8][3] or
            slots[11][0:2] != (89, 41562112) or slots[11][3] or
            any(state[11] != at_risk[11] for _, _, _, state in picks[first:last+1])):
        return None
    reads = [e for e in events if e["update"] == 44 and e["group"] == 234]
    if len(reads) != 1:
        return None
    return dict(trigger=58, preserve=234, alternate=89, trigger_update=15, reload_update=44,
                snapshots=last-first+1, duration=reads[0]["duration"], held=reads[0]["held"])


def verify_retention(before, after, control, trial):
    """Check the one return override, the actual slot reuse and disc traffic."""
    require(control["opening_reuse"], "Missing reference eviction")
    lines = after("early225.tsv").splitlines()
    require(len(lines) == 1 and len(lines[0].split()) == 9, "Expected one selection override")
    field, step, group, old, new, need, kind, slot_kind, ret = map(int, lines[0].split())
    require((step, group, old, new) == (16, 58, 8, 11) and
            (need, kind, slot_kind, ret) == (7808, 1, 1, 0x06016992),
            "Wrong selection override")
    markers = [int(a[0]) for a in map(bytes.split, after("pick.tsv").splitlines())
               if a[1:5] == [b"16", b"pick", b"1", b"58"]]
    require(markers == [field], "Unmatched selection field")
    picks = opening_picks(after("pick.tsv"))
    reference = opening_picks(before("pick.tsv"))
    # The low RAM picker can poll more than once during a drive wait.
    require([(u, g, s) for u, g, s, _ in picks if 4 <= s < 12] ==
            [(15, 95, 5), (15, 58, 11)], "Different cartridge picks")
    index = next(i for i, (_, g, s, _) in enumerate(picks) if (g, s) == (58, 11))
    initial = picks[index][3]
    require(initial == next(state for _, g, s, state in reference if (g, s) == (58, 8)),
            "Different initial slots")
    # A call can finish between samples. A refreshed timestamp alone also
    # occurs on a preload, so report the actual active count separately.
    touched = False
    active = False
    for update, _, _, state in picks[index+1:]:
        a, b = (tuple(map(int, state[i].split(b":"))) for i in (8, 11))
        require(len(a) == len(b) == 4 and a[:2] == (234, 41512960) and b[:2] == (58, 41562112),
                "Program displaced or moved")
        if update < 44:
            require(state[8] == initial[8], "Early change to retained program")
        elif a[2] > int(initial[8].split(b":")[2]):
            touched = True
            active |= a[3] > 0
    require(touched, "Missing reuse timestamp")
    loads = [a for a in map(bytes.split, after("keep.tsv").splitlines())
             if a[2] == b"load" and a[1] == b"16" and a[4] == b"58"]
    require(len(loads) == 2 and int(loads[0][0]) >= field and
            [tuple(map(int, (a[3], a[5], a[6], a[7]))) for a in loads] ==
            [(0, 41562112, 16384, 0), (1, 41562112, 16384, 0)], "Wrong program destination")
    require([(e["update"], e["group"]) for e in trial["programs"] if e["update"] <= 44]
            == [(15, 95), (15, 58)], "Unexpected opening reads")
    return dict(field=field, bytes_needed=need, return_address=ret, touch_update=44, sampled_active=active,
                later_reads=[e["update"] for e in trial["programs"] if e["group"] == 234])


def drive_report(read, stream, files, table, *, spans=None):
    fields, _ = step_records(read("step.tsv"), 4000)
    log = list(stream)
    disk = measure(read, iter(log), files, 4000, 5, {})
    frames = picture_changes(read("visible.bin"), fields[5], fields[-1])
    intervals = list(commands(log, files, fields[0]-60))
    if spans is not None:
        spans.extend(windows(fields, intervals))
    gaps = display_gaps(frames, intervals, fields[5], fields[-1])
    base, = (a for a, _, n in files if n == "OVL.BIN")
    holds = overlap(frames, intervals)
    events = programs(intervals, holds, fields, base, table)
    romd, = (a for a, _, n in files if n == "ROMD.BIN")
    reads = data_reads(intervals, fields, romd)
    require(len(reads) == disk["by_file_type"]["data"], "Data command count mismatch")
    require(len(events) == disk["by_file_type"]["program"], "Program count mismatch")
    return dict(total_fields=fields[-1]-fields[0], commands=disk["commands"],
                by_file=disk["by_file_type"], repeated_data=disk["repeated_sectors"]["data"],
                holds=pressure(fields, holds), programs=events, data_reads=reads, display=gaps)


def check_lineup(read):
    """Reject other teams even if the same four tables fit at the same addresses."""
    ram = read("ram0.bin")
    require(len(ram) == 65536 and struct.unpack_from(">4H", ram, 0x40b0) == (18, 36, 38, 40)
            and ram[0x4113] == 3 and struct.unpack_from(">2H", ram, 0x40d8) == (16, 56),
            "Different fighters, stage or assists")
    entries = []
    for line in read("gran67.tsv").splitlines():
        row = line.split()
        if row[2:3] == [b"enter"]:
            require(len(row) == 8, "Malformed table registration")
            if int(row[4]) == 0:
                entries.append(int(row[3]))
    require(entries == [63, 18, 38, 51], "Different registered tables")


def plan(romg, romd, readers):
    check_training(readers)
    for read in readers:
        check_lineup(read)
    lineup = dict(roster=[18, 36, 38, 40], stage=3)
    history = [matched_trace(read, n, lineup)
               for read, n in zip(readers, (4000, 4000, 4100), strict=True)]
    trained = select(checked_tables(romg, (991, 194, 458, 880)), history)
    stage, keys = direct(romg, romd, trained, history)
    return history, trained, stage, keys


def check(before, after, logs, files, origin, romg, romd, profile, library, pack, table, *,
          six=False, working=False, borrow=False, combined=False, pin_pair=False, retain_234=False):
    require(not retain_234 or pin_pair, "Retention requires protected pair")
    try:
        after("early225.tsv")
    except (FileNotFoundError, KeyError):
        require(not retain_234, "Missing retention trace")
    else:
        require(retain_234, "Selection override requires --retain-234")
    require(not pin_pair or combined, "Pinned pair requires combined placement")
    require(not borrow or (working and six), "Borrow requires the six-input working set")
    require(not combined or (working and six and not borrow), "Conflicting combined layout")
    before, a = scope(before, origin)
    after, b = scope(after, origin)
    check_lineup(before)
    check_lineup(after)
    baseline, trial = (effects(r, 4000) for r in (before, after))
    mode = sound_mode(baseline)
    require(sound_mode(trial) == mode, "Different first use of effect 611")
    with logs[1].open(encoding="ascii") as log:
        if six:
            layout = "borrow" if borrow else "working" if working else "base"
            if combined:
                layout = "combined"
            transfer = delivery(after, log, six=mode, layout=layout, pin_pair=pin_pair)
        else:
            transfer = delivery(after, log, extended=True, unused=mode == "unused", later=mode == "later")
    history, trained, stage, keys = profile
    recorded = verify(romg, romd, trained, after, 4000, direct_histories=None if combined else history,
                      combined_stage=stage if combined else None)
    ownership = verify_ownership(after, 4000)
    # The recorder opens the consumption log only on the first hit.
    try:
        observed = after("inline106.tsv")
    except (FileNotFoundError, KeyError):
        observed = b""
    if combined and origin == 65000:
        def callers(read):
            fields, _ = step_records(read("step.tsv"), 4000)
            return read("consumer84.bin"), fields[-1]
        inline = inactive_inline(callers(before), callers(after), after("sparse85.tsv"), observed,
                                 retained=retain_234)
    else:
        inline = consumed(after("sparse85.tsv"), observed, allow_misses_only=True)
    bank = replay(after, 4000, romd, keys, packed_groups(romd, keys, pack), library,
                  wide=True, shared=True, verify_front=True, reserve_pages=21 if working else None,
                  borrow=borrow)
    demand = audit(after, catalog(romg)[0], stage, keys)
    comparison = compare_partner(before, after, recorded, direct=True, origin=origin, borrow=borrow,
                                 combined=combined, retain_234=retain_234)
    require(ownership["installed_update"] == comparison["calls"]["first_step"], "Reader activation")
    spans = []
    for label, read, log in zip(("control", "trial"), (before, after), logs, strict=True):
        spans.append([])
        with log.open(encoding="ascii") as stream:
            disk = drive_report(read, stream, files, table, spans=spans[-1])
        row = comparison[label]
        fields, _ = step_records(read("step.tsv"), 4000)
        row["meter_peak"] = peak_window(read("visible.bin"), fields, row["meter"]["worst"])
        require(row["held_fields_30"] == disk["holds"]["held"], "Incomplete hold attribution")
        row["drive"] = disk
        if combined:
            disk["opening_reuse"] = opening_reuse(read("pick.tsv"), disk["programs"])
    if retain_234:
        comparison["retention"] = verify_retention(before, after, comparison["control"]["drive"],
                                                  comparison["trial"]["drive"])
        require(comparison["retention"]["later_reads"] == ([1615] if origin == 3948 else []),
                "Wrong later program reads")
    comparison["paired_windows"] = paired_windows(*spans)
    return dict(comparison=comparison, boundaries=[a, b], opening=transfer, effect_611=mode,
                starts=starts(baseline, trial), stage=recorded, ownership=ownership, inline=inline,
                bank=bank, demand=demand)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--origin", type=int, required=True,
                        choices=(3948, 23000, 30200, 39600, 45000, 55000, 65000))
    parser.add_argument("--logs", type=Path, nargs=2, required=True)
    parser.add_argument("--six", action="store_true", help="verify the six-effect opening instead")
    parser.add_argument("--pin-pair", action="store_true", help="check protected 611 and split 612")
    parser.add_argument("--retain-234", action="store_true", help="verify the opening slot experiment")
    parser.add_argument("--batches", action="store_true", help="verify larger fighter sound reads with --six")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--borrow", action="store_true", help="check the borrowed-line reader and DLL")
    mode.add_argument("--combine", type=Path, nargs=3, metavar=("STOCK39600", "STOCK45000", "STOCK55000"),
                      help="add three stock inputs and exchange direct and compressed keys")
    parser.add_argument("--working", type=Path, nargs=3, metavar=("DIR3948", "DIR23000", "DIR30200"),
                        help="rebuild the measured six-input bank with --six --batches")
    parser.add_argument("--train", type=Path, nargs=3, required=True,
                        metavar=("DIR35000", "DIR8240", "DIR17100"))
    args = parser.parse_args()
    if args.pin_pair and not args.combine:
        parser.error("--pin-pair requires --combine")
    if args.batches and not args.six:
        parser.error("--batches requires --six")
    if args.working and not args.batches:
        parser.error("--working requires --batches")
    if (args.borrow or args.combine) and not args.working:
        parser.error("--borrow and --combine each require --working")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
    from romd_blk import pack
    def reader(path):
        return lambda name: (path/name).read_bytes()
    with args.image.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek(2048*(a-150))
            return image.read(2048*(b-a))
        romg, romd = get("ROMG.BIN"), get("ROMD.BIN")
        table = program_table(get("OVL.BIN"))
        if args.six:
            from match_sound import verify_source
            from sound_plan import metadata
            clips = metadata(get("SNDTAB.BIN"))[0]
            verify_source(get, pin_pair=args.pin_pair)
        if args.batches:
            import match_batches
            source = match_batches.sources(get)
    try:
        reader(args.after)("plan217.tsv")
    except (FileNotFoundError, KeyError):
        require(not args.batches, "Missing batch trace")
    else:
        require(args.batches, "Batch trace requires --batches")
    if args.batches:
        trial, _ = scope(reader(args.after), args.origin)
        with args.logs[1].open(encoding="ascii") as drive:
            service = match_batches.check(trial, source, drive)
    training = [reader(p) for p in args.train]
    profile = plan(romg, romd, training)
    if args.combine:
        from match_working_set import combined_layout
        stock = [reader(p) for p in args.working+args.combine]
        stage, keys, _, fit = combined_layout(romg, romd, profile, stock, pack)
        require(len(keys) == 2283 and fit["after"] == 83948 and fit["swaps"] == 84,
                "Unexpected combined placement")
        profile = (*profile[:2], stage, keys)
    elif args.working:
        from match_working_set import expand
        old, keys = expand(romg, profile, [reader(p) for p in args.working])
        require(old == profile[-1] and len(keys) == 1927, "Unexpected working set")
        profile = (*profile[:-1], keys)
    result = check(reader(args.before), reader(args.after), args.logs, files, args.origin,
                   romg, romd, profile, args.library.resolve(), pack, table,
                   six=args.six, working=bool(args.working), borrow=args.borrow, combined=bool(args.combine),
                   pin_pair=args.pin_pair, retain_234=args.retain_234)
    if args.six:
        from match_sound import missed_starts
        for label, path in (("control", args.before), ("trial", args.after)):
            read, _ = scope(reader(path), args.origin)
            fields, _ = step_records(read("step.tsv"), 4000)
            result["comparison"][label]["missed_starts"] = missed_starts(
                read, effects(read, 4000), clips, fields[-1])
    if args.combine:
        result["fit"] = fit
    if args.batches:
        result["batches"] = service
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
