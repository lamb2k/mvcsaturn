"""Screen partner data for the Trial 4 preload. No image writes."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from compare import require
from drive_overlap import directory
from granule_plan import inventory, plan
from granule_profile import checked_tables
from sparse_replay import select


ARENA = 278528
LIMIT = 320
PARTNERS = {36: 12, 38: 6, 40: 2, 42: 22, 44: 30}


def catalog(romg):
    """Walk the file order in maker/data/data11.py, including the three late entries."""
    order = list(range(2, 46, 2))+list(range(48, 58))+[63, 62, 61, 60]
    offsets, lengths = [], {}
    start = 0
    for entry in order:
        require(start+8 <= len(romg), "Short directory")
        n, zero, head = struct.unpack_from(">HHI", romg, start)
        require(n and not zero and head == (8+2*n+63) & ~63, "Bad header")
        offsets.append(start//2048)
        lengths[entry] = head+64*n
        start += (lengths[entry]+2047) & ~2047
    require(start == len(romg) and offsets[order.index(51)] == 880, "Unexpected Trial 4 directory")
    return dict(zip(order, checked_tables(romg, offsets), strict=True)), lengths


def cold(tables, lengths, roster, stage):
    """Model an empty arena, no retained selections, temporary tables or optional loads."""
    require(len(roster) == 4 and all(i in range(2, 46, 2) for i in roster)
            and 0 <= stage < 10, "Unsupported roster or stage")
    first, partner, opponent, other = roster
    order = list(dict.fromkeys([63, first, opponent, partner, other, 48+stage]))
    loaded, skipped, used, resident, pages = [], [], 0, set(), set()
    for entry in order:
        if used+lengths[entry] > ARENA:
            skipped.append(entry)
            continue
        loaded.append(entry)
        used += lengths[entry]
        for k in tables[entry]:
            if len(pages) < LIMIT or k//64 in pages:
                pages.add(k//64)
                resident.add(k)
    target = set().union(*(tables[i] for i in order))
    return dict(roster=roster, stage=stage, loaded=loaded, skipped=skipped, used=used,
                free=ARENA-used, pages=len(pages), mapped=len(resident),
                missing_by_entry={i: len(set(tables[i])-resident) for i in order},
                union_keys=len(target), union_pages=len({k//64 for k in target}),
                union_bytes=((8+2*len(target)+63) & ~63)+64*len(target))


def bridge(keys, unavailable, alternate, attainable, pages, page_limit):
    """Fill small internal gaps. Prefer short holes with more partner evidence."""
    ordered = sorted(keys)
    result = set(keys)
    holes = []
    for left, right in zip(ordered, ordered[1:]):
        if right-left <= 5:
            gap = set(range(left+1, right))-unavailable
            if gap and 0x5500 not in gap:
                holes.append((len(gap), -len(gap.intersection(alternate)), left, gap))
    for n, _, _, gap in sorted(holes):
        if len(result)+n not in attainable:
            continue
        if len(pages | {k//64 for k in result | gap}) <= page_limit:
            result.update(gap)
    return result


def supplement(tables, pairs, trained, page_limit, *, gaps=False):
    earlier, stage = tables[:-1], tables[-1]
    owners, groups = inventory(earlier, stage)
    attainable = {0}
    for group in groups:
        attainable |= {n+len(group) for n in attainable}
    resident = set(owners) | set(stage)
    pages = {k//64 for k in resident}
    choices = {}
    for fighter, (alternate, base) in pairs.items():
        new = (set(alternate) & set(base)) - resident - trained
        require(0x5500 not in new, "Reserved title key")
        count = len(pages | {k//64 for k in new})
        choices[fighter] = dict(keys=len(new), pages=count)
        if not new or len(new) not in attainable or count > page_limit:
            continue
        if gaps:
            new = bridge(new, resident | trained, alternate, attainable, pages, page_limit)
        requests = [(k*64, 1, 0) for k in sorted(new)]
        result = plan(earlier, stage, requests, page_limit)
        require(set(result)-resident == new, "Incomplete partner coverage")
        return fighter, result, choices
    return None, list(stage), choices


def stage_three(romg, trained, *, gaps=False):
    # Recorded entries 63, 18, 38 and 51 in load order. Try the two partners
    # in roster order. The original wide bank stays unchanged in this test.
    common, first, second, stage, p1, base1, p2, base2 = checked_tables(
        romg, (991, 194, 458, 880, 382, 118, 547, 0))
    require(len(trained) == 1682 and len(stage) == 484, "Unexpected stage profile")
    return supplement([common, first, second, stage],
                      {36: (p1, base1), 40: (p2, base2)}, trained, 295, gaps=gaps)


def profile(tables, lengths, roster, stage, trained, *, gaps=False):
    report = cold(tables, lengths, roster, stage)
    report["selected"] = None
    order = report["loaded"]
    if order[-1] != 48+stage or report["pages"] > 295:
        return report
    pairs = {i: (tables[i], tables[PARTNERS.get(i, i)]) for i in (roster[1], roster[3])
             if i in report["skipped"]}
    original = [tables[i] for i in order]
    partner, result, options = supplement(original, pairs, trained, 295, gaps=gaps)
    report.update(selected=partner, screened=options, added=len(set(result)-set(original[-1])))
    return report


def loader_sum(raw):
    value = 1469598103934665603
    for byte in raw:
        value = ((value ^ byte)*1099511628211) & 0xffffffffffffffff
    return f"{value:016x}".encode()


def verify(romg, romd, trained, read, last, *, gaps=False, direct_histories=None, mixed=False,
           combined_stage=None, predicted=False, targeted=False):
    """Validate the runtime selection, registration and checked return addresses."""
    from granule_budget import unit
    from granule_report import opening, check_reads
    from compare import step_records
    fields, _ = step_records(read("step.tsv"), last)
    require(last == 4000 and fields[0] == (6951 if predicted else 6942), "Wrong fight")
    opening_ram = read("ram0.bin")
    require(not targeted or predicted, "Stage filtering requires the prediction setup")
    if predicted:
        require(combined_stage is not None and struct.unpack_from(">2H", opening_ram, 0x40d8) == (16, 56),
                "Wrong prediction setup")
    require(len(opening_ram) == 65536 and opening_ram[0x4113] == 3 and
            struct.unpack_from(">4H", opening_ram, 0x40b0) == (18, 36, 38, 2 if predicted else 40),
            "Wrong matchup")
    require(not mixed or direct_histories is not None, "Mixed placement needs training")
    if combined_stage is not None:
        require(not (gaps or mixed or direct_histories is not None), "Conflicting combined layout")
        keys = combined_stage
    elif direct_histories is not None:
        from dual_partner import direct
        require(not gaps, "Incompatible plans")
        keys, _ = direct(romg, romd, trained, direct_histories, mixed=mixed)
    else:
        fighter, keys, _ = stage_three(romg, trained, gaps=gaps)
        require(fighter == 36, "Different partner")
    require(len(keys) == 484, "Different plan")
    raw = bytearray(romg[880*2048:896*2048])
    require(loader_sum(raw) == b"d4cc290ff0356fcd", "Wrong original table")
    struct.pack_into(">484H", raw, 8, *keys)
    raw[1024:32000] = b"".join(unit(romd, k) for k in keys)
    if combined_stage is not None:
        from stage_transfer import COMBINED, PREDICTED, TARGETED
        expected = TARGETED if targeted else PREDICTED if predicted else COMBINED
        require(loader_sum(raw) == expected[0][2], "Unexpected combined stage")
    _, check = opening(read, fields[0])
    require(check == loader_sum(raw), "Different fight table")
    frame, step, total, verified, lost, wrong, pages = map(int, read("map68.tsv").split())
    require(fields[0] <= frame <= fields[1] and step == 1 and total == verified == 3817
            and lost == wrong == 0 and 0 < pages <= 295, "Bad registration")
    original, = checked_tables(romg, (880,))
    usage = check_reads(read("reads68.tsv"), keys, original, last)
    return dict(registration=frame, tables=pages, checksum=check.decode(), **usage)

# Space-separated pad columns for steps 0..4000 from the original input histories.
PADS = {
    8240: "9fdab2f9a0d421909577e5fb6c8d530fa5bac426833edda1a6b15bc820976272",
    35000: "0fed22de2167ae01fb4af5122853aa80d24bee9127b5516f18baee35c537a4ef",
    3948: "6eca446b4b06ac3032b4b6a628291cd1ea6b132f98c5a7d8c4713bf431d2cf72",
    23000: "36d2d433d11a183015e3a6058e1c9d5cc438f18be51a31adda8bc069a8db71e4",
    30200: "e274561a58a3fbd17676c5a629310230cdfab91dcbb23792b2bfcd6098f246b4",
    39600: "076bc37d03960834b7991c7d64ae1dec04cefadc06e3cd1fc1bbd24366d6dc2a",
    45000: "473e27b63df3a66bd72f9a61e3ea1f3aabd3ed54d01a41c3364d10bb3347777b",
    55000: "2a60b3bbe26674df6492ab2c54f5dca86f2cd7f85477ba3932e335af547a8a3e",
    65000: "340d02db5fb0243bf59d6c102e27d286576987bb6b4a2c2e47644a5886d9b7b0",
}


def check_origin(rows, origin):
    from compare import STEP
    pad = STEP.index("pad")
    digest = hashlib.sha256(" ".join(row[pad] for row in rows).encode("ascii")).hexdigest()
    require(origin in PADS and digest == PADS[origin], "Unexpected input sequence")


def compare_partner(before, after, recorded, *, direct=False, mixed=False, origin=3948,
                    opening_plan=None, borrow=False, combined=False, retain_234=False, predicted=False,
                    targeted=False):
    """Check a stage intervention at update zero separately from reader-only timing."""
    from compare import GAME, measure, picture_changes
    from effect_delays import changes, effects
    from granule_report import opening
    from park_check import music
    from preload_tiles import compare_tiles
    from sparse_trial import counters, front_stats, returns, underruns

    def summarize(read, checksum):
        rows, _, program, _, metrics = measure(read, 4000)
        fields = [int(row[1]) for row in rows]
        initial, observed = opening(read, fields[0])
        require(observed == checksum, "Unexpected table")
        lo, hi = fields[5], fields[4000]
        sounds = effects(read, 4000)
        metrics.update(pictures=len(picture_changes(read("visible.bin"), lo, hi)),
                       fields_after_1500=hi-fields[1500], meter=counters(read("visible.bin"), lo, hi),
                       first_music=music(read, fields[0])-fields[0],
                       underruns=underruns(read("snd.tsv"), fields[0], hi),
                       missing=[(v["clip"], v["occurrence"]) for v in sounds if v["delay"] is None])
        return rows, initial, [p[0] for p in program], sounds, metrics

    require(before("ram0.bin") == after("ram0.bin") and len(after("ram0.bin")) == 65536,
            "Different opening RAM")
    a, b = before("ram.bin"), after("ram.bin")
    require(len(a) == len(b) == 41*65536 and
            all(a[i:i+4096] == b[i:i+4096] for i in range(0x3000, len(a), 65536)),
            "Different fighter samples")
    x, pre, programs, sounds, control = summarize(before, b"d4cc290ff0356fcd")
    y, post, other, voices, trial = summarize(after, recorded["checksum"].encode())
    require(pre == post and x[0] == y[0], "Selection or opening changed")
    check_origin(x, origin)
    require(all(p[i] == q[i] for p, q in zip(x, y, strict=True) for i in GAME),
            "Gameplay changed")
    if retain_234:
        from opening_programs import retained_requests
        require(combined and opening_plan is None, "Conflicting program experiments")
        trial["retained_requests"] = retained_requests(before, after, programs, other, later=origin == 3948)
    elif opening_plan is None:
        require(programs == other, "Program request order changed")
    else:
        # Running a program from its saved pages bypasses the ordinary lookup.
        # Verify every outer request and the exact substitutions instead.
        from opening_programs import audit
        table, plan = opening_plan
        trial["opening_programs"] = audit(before, after, table, plan["groups"])
    changes(sounds, voices)
    first = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), None)
    calls = returns(after("sparse85.tsv"), 4000, helpers=True, split=after("split88.tsv"))
    require(not (direct and mixed), "Conflicting placements")
    require(not targeted or predicted, "Stage filtering requires the prediction setup")
    if combined or predicted:
        from dual_partner import verify_ownership
        from stage_transfer import COMBINED, PREDICTED, TARGETED
        require(not predicted or (not combined and not retain_234 and opening_plan is None),
                "Conflicting prediction experiment")
        expected = TARGETED if targeted else PREDICTED if predicted else COMBINED
        require(direct and not borrow and recorded["checksum"] == expected[0][2].decode(),
                "Different combined placement")
        calls["ownership"] = verify_ownership(after, 4000, predicted=predicted)
        require(calls["first_step"] == calls["ownership"]["installed_update"], "Bad reader start")
    elif mixed or origin != 3948:
        # Combined stage/reader diagnostics. Different moves can trigger the
        # first eligible request at different times. Verify the input, stage
        # and actual installation independently of the update-279 experiment.
        from dual_partner import verify_ownership
        expected = "6e856e174b19b452" if mixed else "751cfb61fae1b87b"
        require((mixed or direct) and recorded["checksum"] == expected, "Different placement")
        calls["ownership"] = verify_ownership(after, 4000)
        require(calls["first_step"] == calls["ownership"]["installed_update"], "Bad reader start")
    elif direct:
        # The changed stage now serves the former activation request.
        # Keep this separate from the original update-279 comparison.
        require(recorded["checksum"] == "751cfb61fae1b87b" and calls["first_step"] == 331,
                "Different direct placement recording")
    else:
        require(calls["first_step"] == 279, "Reader started at a different step")
    calls["front"] = front_stats(after("full86.tsv"), calls, 4000, borrow=borrow)
    return dict(origin=origin, control=control, trial=trial, first_different_row=first,
                reader_opening_unchanged=not (direct or mixed) and
                (first is None or first >= calls["first_step"]),
                calls=calls, tiles=compare_tiles(before, after, 4000))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--roster", type=int, nargs=4, required=True, metavar=("P1", "P1B", "P2", "P2B"))
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--verify", type=Path, help="check the slow stage 3 partner recording")
    parser.add_argument("--against", type=Path, help="compare with the matched passive control")
    parser.add_argument("--gaps", action="store_true", help="bridge short gaps in the partner list")
    parser.add_argument("--train", type=Path, nargs=3, metavar=("SLOW35000", "SLOW8240", "SLOW17100"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--direct", action="store_true", help="map frequent fills")
    mode.add_argument("--mixed", action="store_true", help="map partner 36 and frequent fills")
    parser.add_argument("--origin", type=int, choices=sorted(PADS), default=3948)
    parser.add_argument("--opening-programs", action="store_true",
                        help="verify first-read retention using the same three training runs")
    parser.add_argument("--only-program", type=int, help="test just one predicted program")
    args = parser.parse_args()
    placement = args.direct or args.mixed
    if args.only_program is not None and not args.opening_programs:
        parser.error("--only-program needs --opening-programs")
    if args.opening_programs and not (args.direct and args.against and args.train):
        parser.error("opening programs require --direct, --against and --train")
    if placement and (not args.verify or args.gaps):
        parser.error("direct and mixed layouts need --verify and cannot use --gaps")
    if args.origin != 3948 and not (placement and args.against):
        parser.error("other inputs need a placement and --against")
    if args.against and not args.verify:
        parser.error("--against needs --verify")
    with args.image.open("rb") as iso:
        files = directory(iso)
        opening_plan = None
        if args.opening_programs:
            import opening_programs
            (a, b), = [(a, b) for a, b, name in files if name == "OVL.BIN"]
            iso.seek((a-150)*2048)
            ovl = iso.read((b-a)*2048)
            predicted = opening_programs.train([lambda n, p=p: (p/n).read_bytes() for p in args.train],
                                               ovl, args.only_program)
            opening_plan = opening_programs.directory(ovl), predicted
        (a, b), = [(a, b) for a, b, name in files if name == "ROMG.BIN"]
        iso.seek((a-150)*2048)
        romg = iso.read((b-a)*2048)
        if args.verify:
            (a, b), = [(a, b) for a, b, name in files if name == "ROMD.BIN"]
            iso.seek((a-150)*2048)
            romd = iso.read((b-a)*2048)
    tables, lengths = catalog(romg)
    trained = set()
    if args.train:
        require(args.roster == [18, 36, 38, 40] and args.stage == 3, "Wrong training matchup")
        from match_reads import matched_trace
        match = dict(roster=args.roster, stage=args.stage)
        histories = [matched_trace(lambda name: (path/name).read_bytes(), last, match)
                     for path, last in zip(args.train, (4000, 4000, 4100), strict=True)]
        trained = select([tables[i] for i in (63, 18, 38, 51)], histories)
        stage_three(romg, trained, gaps=args.gaps)
    result = profile(tables, lengths, args.roster, args.stage, trained, gaps=args.gaps)
    if args.verify:
        require(args.train, "Training recordings required")
        if placement:
            result = cold(tables, lengths, args.roster, args.stage)
            result["placement"] = "partner plus frequent fills" if args.mixed else "frequent fills"
        result["runtime"] = verify(romg, romd, trained, lambda name: (args.verify/name).read_bytes(),
                                   4000, gaps=args.gaps, direct_histories=histories if placement else None,
                                   mixed=args.mixed)
        if args.against:
            if opening_plan:
                result["first_read_plan"] = opening_plan[1]
            result["comparison"] = compare_partner(lambda name: (args.against/name).read_bytes(),
                                                   lambda name: (args.verify/name).read_bytes(),
                                                   result["runtime"], direct=args.direct, mixed=args.mixed,
                                                   origin=args.origin, opening_plan=opening_plan)
    print(json.dumps(result, indent=2))
