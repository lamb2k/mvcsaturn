"""Compare the Trial 4 MX09 carry experiment with its protected-pair control."""
import argparse
import json
from pathlib import Path

from compare import GAME, require, step_records, measure, picture_changes
from drive_overlap import directory, commands
from dual_partner import verify_ownership
from effect_delays import changes, effects
from evictions import ownership
from granule_report import opening
from match_carry import deliveries
import match_batches
from match_sound import verify_source
from match_stalls import check_lineup, drive_report, scope, sound_mode, starts
from park_check import music
from preload_replay import residency
from preload_tiles import tiles
from slot_pressure import directory as program_table
from sparse_trial import counters, underruns
from stage_transfer import COMBINED, report as delivery


def transfer(rows):
    stages = [list(map(int, row.split())) for row in rows.splitlines()]
    require(len(stages) == 4 and all(len(x) == 13 for x in stages), "Incomplete carry")
    fields = []
    sites = (0x601e650, 0x601e654, 0x6023c60, 0x6023c64)
    for i, row in enumerate(stages):
        stage, field, step, pc, mode, level, a, b, count, size, job, state, reg = row
        require(stage == i and not step and pc == sites[i] and level == 3 and b == 0x00260028
                and (mode, a) == ((4, 0x00220024) if i < 2 else (8, 0x00120024)),
                "Wrong selection or handoff")
        require((count, size, job, state, reg) == (83, 339968, 0xffffffff, 1 if i == 2 else 2, 1),
                "Unverified pack or busy loader")
        require(not fields or field > fields[-1], "Unordered carry")
        fields.append(field)
    return fields


def verify_loads(before, after, times):
    """Both the menu load and the control's second load must match the original file."""
    first, second, finished = deliveries(before)
    def rows(data):
        return [a for a in map(bytes.split, data.splitlines()) if a[3] == b"MX09.BIN"]
    require(rows(before)[:17] == rows(after) and first < times[0], "Changed or repeated menu load")
    return dict(first_complete=first, original_second_start=second, original_second_end=finished,
                sectors_removed=166, save_fields=times[1]-times[0], restore_fields=times[3]-times[2])


def verify_pages(read, times, end):
    """Check the temporary claim at field changes and program cache calls."""
    start = times[0]
    mapping = read("rkpg.bin")
    series = [(f, *ownership(row, mapping)[0][1:]) for f, row in
              residency(read("residency25.bin"), start, end) if start <= f <= end]
    series.extend(r for r in ownership(read("rk.bin"), mapping) if start <= r[0] <= end)
    return verify_claims(series, times)


def verify_claims(series, times):
    _, saved, restore, finished = times
    expected = set(range(574, 657))
    dest = set(range(33)) | set(range(42, 54)) | {60, 179, 180} | set(range(574, 609))
    full = published = 0
    for field, programs, owners, _ in series:
        temp = {i for i, value in enumerate(owners) if value == 0xec}
        require(temp <= expected and not temp & programs, "Temporary graphic overlaps code")
        if saved < field < restore:
            require(temp == expected, "Lost temporary pack")
            full += 1
        if field > finished:
            require(not temp, "Temporary allocation leaked")
        if field > finished:
            require({i for i, x in enumerate(owners) if x == 2} == dest and not (programs & dest),
                    "Incorrect restored allocation")
            published += 1
    require(full and published, "Missing ownership observations")
    return dict(full=full, published=published)


def metrics(read, fields):
    rows, _, requests, _, result = measure(read, 4000)
    lo, hi = fields[5], fields[-1]
    visual = read("visible.bin")
    result.update(start=fields[0], update5=lo, finish=hi, after1500=hi-fields[1500],
                  meter=counters(visual, lo, hi), pictures=len(picture_changes(visual, lo, hi)),
                  first_music=music(read, fields[0])-fields[0], underruns=underruns(read("snd.tsv"), fields[0], hi))
    return result, [x[0] for x in requests]


def sources(image, files):
    def get(name):
        (a, b), = [(a, b) for a, b, n in files if n == name]
        image.seek(2048*(a-150))
        return image.read(2048*(b-a))
    verify_source(get, pin_pair=True)
    return [match_batches.sources(get, carry=flag) for flag in (False, True)]


def count_commands(log, files, since):
    (lo, hi), = [(start, end) for start, end, name in files if name == "MX09.BIN"]
    return sum(lo <= fad < hi for _, _, _, (fad, _) in commands(log, files, since))


def check(before, after, origin, logs, files, table, source, *, early_eight=False):
    (a, control_scope), (b, trial_scope) = (scope(read, origin) for read in (before, after))
    times = transfer(b("carry227.tsv"))
    load = verify_loads(a("ldchk.tsv"), b("ldchk.tsv"), times)
    load["commands"] = [count_commands(log, files, times[0]) for log in logs]
    require(load["commands"][0] > 0 and not load["commands"][1], "Unexpected second drive request")
    profiles = []
    for read, log, carry in zip((a, b), logs, (False, True), strict=True):
        check_lineup(read)
        fields, rows = step_records(read("step.tsv"), 4000)
        pre, checksum = opening(read, fields[0])
        require(checksum == COMBINED[0][2], "Wrong stage table")
        ev = effects(read, 4000)
        result, requests = metrics(read, fields)
        result["stage"] = delivery(read, log, layout="combined", six=sound_mode(ev), pin_pair=True,
                                   carry=carry)
        # The early eight-sector trial uses the original 8/8/7 byte ranges
        # while keeping the earlier opening and page ownership of the carry.
        plan = source[int(carry and not early_eight)]
        result["batches"] = match_batches.check(read, plan, log, carry=carry,
                                                early_eight=carry and early_eight)
        result["bank"] = verify_ownership(read, 4000, carry=carry, early_eight=carry and early_eight)
        disk = drive_report(read, log, files, table)
        result["commands"] = disk["commands"]
        result["by_file"] = disk["by_file"]
        require(result["held_fields_30"] == disk["holds"]["held"], "Hold mismatch")
        result["tiles"], _, misses, _ = tiles(read, fields[5], fields[160], fields[4000])
        profiles.append((result, rows, pre, requests, ev, misses))
    left, x, pre, programs, sound, missed = profiles[0]
    right, y, post, other, voices, current = profiles[1]
    require([r for r in pre if int(r[0]) < times[0]] == [r for r in post if int(r[0]) < times[0]],
            "Different loads before the save")
    load["setup_delta"] = right["update5"] - left["update5"]
    load["through_finish_delta"] = right["finish"] - left["finish"]
    require(times[-1] < right["start"], "Copy overlapped gameplay")
    require(all(p[k] == q[k] for p, q in zip(x, y, strict=True) for k in GAME), "Different gameplay")
    # This is a diagnostic comparison. Keep the opening discrepancy visible
    # and leave the release and ordinary preload comparisons strict.
    delta = [(hex(i), p, q) for i, (p, q) in enumerate(zip(a("ram0.bin"), b("ram0.bin"), strict=True))
             if p != q]
    require(delta == [("0x442d", 6, 5), ("0x448b", 113, 114), ("0x4494", 126, 73),
                      ("0x4495", 42, 183)], "Unexpected opening RAM differences")
    ra, rb = a("ram.bin"), b("ram.bin")
    require(len(ra) == len(rb) == 41*65536 and
            all(ra[i:i+4096] == rb[i:i+4096] for i in range(0x3000, len(ra), 65536)),
            "Different fighter samples")
    require(programs == other, "Different program sequence")
    changes(sound, voices)
    return dict(control=left, trial=right, carry=load, starts=starts(sound, voices),
                recording_windows=[control_scope, trial_scope],
                diagnostic_only=True, opening_ram_changes=delta,
                extra_tiles=sum((current-missed).values()), fewer_tiles=sum((missed-current).values()),
                claims=verify_pages(b, times, right["finish"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("origin", type=int)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--logs", type=Path, required=True, nargs=2)
    parser.add_argument("--early-eight", action="store_true", help="require 8/8/7 sectors on early SND18")
    args = parser.parse_args()
    with args.image.open("rb") as image:
        files = directory(image)
        start, end, _ = next(row for row in files if row[2] == "OVL.BIN")
        image.seek((start-150)*2048)
        table = program_table(image.read((end-start)*2048))
        source = sources(image, files)
    logs = [p.read_text(encoding="ascii").splitlines() for p in args.logs]
    print(json.dumps(check(lambda n: (args.before/n).read_bytes(), lambda n: (args.after/n).read_bytes(),
                           args.origin, logs, files, table, source, early_eight=args.early_eight), indent=2))
