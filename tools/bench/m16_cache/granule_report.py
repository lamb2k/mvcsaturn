"""Compare stage-3 preload experiments where the reader can skip data calls."""
import argparse
import json
from pathlib import Path

from compare import GAME, STEP, changes, measure, require
from effect_delays import effects
from park_check import music


def opening(read, first):
    rows = [line.split() for line in read("ldchk.tsv").splitlines()]
    require(rows and all(len(r) == 9 and r[7] == b"same" for r in rows),
            "Unverified loader data")
    stage = [r for r in rows if r[3:7] == [b"ROMG.BIN", b"880", b"16", b"32768"]]
    require(len(stage) == 2 and int(stage[0][0]) < first <= int(stage[1][0])
            and stage[0][-1] == b"d4cc290ff0356fcd",
            "Expected one selection and one fight load")
    return [r for r in rows if int(r[0]) < first], stage[1][-1]


def matched(before, after, a, b, *, spans=False, slots=False, fighter=False):
    require(sum((slots, spans, fighter)) <= 1, "Choose one profile")
    first = int(a[0][1])
    require(first == int(b[0][1]) and before("ram0.bin") == after("ram0.bin")
            and len(before("ram0.bin")) == 65536, "Different opening")
    base, old = opening(before, first)
    trial, new = opening(after, first)
    expected = b"5570bd3bc36da5c2" if spans else b"80835d7553ae879b"
    if slots:
        expected = b"287cada58195f821"
    if fighter:
        expected = b"d4cc290ff0356fcd"
        for read, checksum in ((before, b"d60c1fff4bacd30e"), (after, b"8ad21aec29817ef8")):
            hits = [r for line in read("ldchk.tsv").splitlines()
                    if (r := line.split())[3:7] == [b"ROMG.BIN", b"458", b"89", b"182272"]]
            require(len(hits) == 2 and int(hits[0][0]) < first <= int(hits[1][0])
                    and hits[0][-1] == b"d60c1fff4bacd30e" and hits[1][-1] == checksum,
                    "Wrong fighter table")
    require(base == trial and old == b"d4cc290ff0356fcd" and new == expected,
            "Expected fight-only replacement")
    for step, (x, y) in enumerate(zip(a, b, strict=True)):
        for i in GAME:
            require(x[i] == y[i], f"Different {STEP[i]} at step {step}")
    ra, rb = before("ram.bin"), after("ram.bin")
    require(len(ra) == len(rb) == ((len(a) - 1) // 100 + 1) * 65536, "Short RAM trace")
    for i in range(0x3000, len(ra), 65536):
        require(ra[i:i + 4096] == rb[i:i + 4096], "Different fight RAM sample")


def check_reads(data, keys, original, last, *, fighter=False, stage_head=1024):
    added = set(keys) - set(original)
    hits = 0
    distinct = set()
    prior = (0, 0)
    for line in data.splitlines():
        field, count, address, size, ptr = map(int, line.split())
        offset = ptr - (0x027BF400 + 5568 if fighter else 0x027EBC00 + stage_head)
        require(field >= prior[0] and 1 <= count <= last + 1 and count >= prior[1]
                and 1 <= size <= 64 and 0 <= offset <= 64 * len(keys) - size
                and offset % 64 == address % 64, "Invalid stage read")
        prior = field, count
        key = address // 64
        require(keys[offset // 64] == key
                and keys[(offset + size - 1) // 64] == (address + size - 1) // 64,
                "Wrong stage key")
        if key in added:
            hits += 1
            distinct.add(key)
    require(hits, "No observed use of extra keys")
    return dict(returns_starting_in_added_keys=hits, distinct_start_keys=len(distinct))


def report(before, after, last, keys, original, *, spans=False, slots=False, fighter=False):
    starts_a, starts_b = [], []
    a, _, pa, va, ma = measure(before, last, starts_a)
    b, _, pb, vb, mb = measure(after, last, starts_b)
    matched(before, after, a, b, spans=spans, slots=slots, fighter=fighter)
    field, count, total, checked, lost, wrong, tables = map(int, after("map68.tsv").split())
    require(int(b[0][1]) <= field <= int(b[1][1]) and count == 1
            and total == checked == 3817 and lost == wrong == 0 and 0 < tables <= 320,
            "Incomplete mapping")
    usage = check_reads(after("reads68.tsv"), keys, original, last, fighter=fighter)
    if fighter:
        from granule_fighter import check_early
        usage["early_reads"] = check_early(after("early76.tsv"), set(original) - set(keys),
                                           set(keys) - set(original), int(b[0][1]), field)
    for read, rows, metrics in ((before, a, ma), (after, b, mb)):
        metrics["first_music_field"] = music(read, int(rows[0][1]))
        metrics["fields_after_step_1500"] = int(rows[4000][1]) - int(rows[1500][1])
        metrics["missing_clips"] = [(e["clip"], e["occurrence"]) for e in effects(read, last)
                                    if e["delay"] is None]
    same = [x[0] for x in va] == [x[0] for x in vb]
    return dict(checked_steps=len(a), baseline=ma, trial=mb, usage=usage,
                program_changes=changes(pa, pb, "program"), same_clip_order=same,
                same_start_order=starts_a == starts_b,
                lost_starts=sorted(set(starts_a) - set(starts_b)) if same else None,
                restored_starts=sorted(set(starts_b) - set(starts_a)) if same else None)


if __name__ == "__main__":
    from granule_profile import summarize, table
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "trial", "training", "romg"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--spans", action="store_true", help="Require the paired-key profile")
    mode.add_argument("--slots", nargs=2, type=Path, metavar=("ORIGIN8240", "ORIGIN17100"),
                      help="Keep retained keys in place. Pass origin 35000 as training.")
    mode.add_argument("--fighter", nargs=2, type=Path, metavar=("ORIGIN8240", "ORIGIN17100"),
                      help="Reuse earlier fighter slots. Pass origin 35000 as training.")
    args = parser.parse_args()
    g = args.romg.read_bytes()
    histories = args.slots or args.fighter
    if histories:
        from granule_slots import source, summarize
        if args.fighter:
            from granule_fighter import plan as summarize
        profile, _ = summarize(g, [source(args.training, 4000), source(histories[0], 4000),
                                   source(histories[1], 4100)])
    else:
        if args.spans:
            from granule_spans import summarize
        profile, _ = summarize(g, lambda f: (args.training / f).read_bytes())
    print(json.dumps(report(lambda f: (args.baseline / f).read_bytes(),
                            lambda f: (args.trial / f).read_bytes(), args.last,
                            profile, table(g, 458 if args.fighter else 880), spans=args.spans,
                            slots=args.slots is not None, fighter=args.fighter is not None), indent=2))
