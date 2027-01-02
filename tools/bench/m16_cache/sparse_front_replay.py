"""Replay a recorded split-reader dispatch stream with a counted native reader."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import sys

from compare import require
from drive_overlap import directory
from granule_budget import packed_groups
from granule_profile import checked_tables
from sparse_replay import Reader, bank, check, select, trace
from sparse_trial import front_stats, returns


def interval_counts(expansions, ranges):
    """Map one-based reader calls to half-open zero-based game update ranges."""
    steps = sorted(expansions)
    def before(step):
        i = bisect_right(steps, step)
        return expansions[steps[i-1]] if i else 0
    result = []
    for lo, hi in ranges:
        require(0 <= lo < hi <= 4000, "Invalid expansion window")
        result.append(dict(start=lo, stop=hi, expansions=before(hi)-before(lo)))
    return result


def replay(read, last, data, chosen, blocks, library, wide=False, verify_front=False, ranges=(),
           shared=False, reserve_pages=None, borrow=False):
    require(not shared or wide, "Shared scratch requires the wide adapter")
    require(not borrow or (shared and verify_front), "Borrow needs verified shared replay")
    raw = read("sparse85.tsv")
    calls = returns(raw, last, helpers=True, split=read("split88.tsv"))
    full = read("full86.tsv")
    original = front_stats(full, calls, last, borrow=borrow)
    if borrow:
        from dual_partner import STOP, PAGE
        recorded = iter((s, p) for _, s, p in (map(int, line.split()) for line in full.splitlines())
                        if s <= 4000)
    mode = "shared" if shared else "main" if wide else "tail"
    pages, _ = bank(blocks, mode, reserve_pages=reserve_pages)
    reader = Reader(library, pages, borrow=borrow)
    for k in range(65536):
        check(reader, data, chosen, k*64, 64, 0)
    if wide:
        require(reader.get(min(chosen)*64, 1, 1) is None, "IRQ admitted")
    # Start the timed sequence cold after the exhaustive byte check.
    pages, used = bank(blocks, mode, reserve_pages=reserve_pages)
    reader = Reader(library, pages, borrow=borrow)
    tags = [None]*(32 if wide else 8)
    stats = Counter()
    expansions = {}
    for line in raw.splitlines()[1:]:
        fields = line.split()
        step = int(fields[1])
        if step > 4000:
            break
        addr, size = map(int, fields[4:6])
        key, offset = divmod(addr, 64)
        slot = key % len(tags)
        split = offset+size > 64
        if split:
            hit = check(reader, data, chosen, addr, size, 0)
            stats["split_hits" if hit else "split_misses"] += 1
        elif tags[slot] == key:
            hit = True
            stats["direct"] += 1
        else:
            hit = check(reader, data, chosen, key*64, 64, 0)
            if borrow:
                pointer = STOP-PAGE+64*reader.slot if hit else 0
                require(next(recorded, None) == (step, pointer), "Different borrowed cache line")
            if hit:
                tags[slot] = key
            stats["fills" if hit else "misses"] += 1
        require(hit == (fields[2] == b"hit"), "Recorded result disagrees")
        expansions[step] = int.from_bytes(pages[0][12:16], "big")
    require(not borrow or next(recorded, None) is None, "Unexpected line refill")
    require(max(expansions.values()) > 0, "Use a counted reader with compressed data")
    if verify_front:
        require(all(stats[k] == n for k, n in original.items()), "Different front-cache behavior")
    return dict(packed=used, payload_pages=len(pages)-2, slots=len(tags),
                counts=dict(stats), expansions=max(expansions.values()),
                intervals=interval_counts(expansions, ranges),
                expansions_before_1500=max((v for k, v in expansions.items() if k <= 1500), default=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--train", nargs=2, action="append", required=True, metavar=("DIR", "LAST"))
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--wide", action="store_true")
    parser.add_argument("--both-partners", action="store_true",
                        help="replay the stage 3 dual-partner probe with version 5")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--direct", action="store_true", help="map frequent fills")
    mode.add_argument("--mixed", action="store_true", help="map partner 36 and frequent fills")
    parser.add_argument("--verify-front", action="store_true")
    parser.add_argument("--audit-misses", action="store_true",
                        help="classify small demand misses in a direct or mixed recording")
    parser.add_argument("--inline", action="store_true", help="verify inline106.tsv")
    parser.add_argument("--recurring", type=Path, nargs=3, metavar=("BASE3948", "BASE23000", "BASE30200"),
                        help="train on the three prior stage-only recordings")
    parser.add_argument("--follow", action="store_true", help="also cover later keys in the fill windows")
    parser.add_argument("--window", type=int, nargs=2, action="append", default=[],
                        metavar=("START", "STOP"), help="count expansions from START up to but excluding STOP")
    args = parser.parse_args()
    if args.follow and not args.recurring:
        parser.error("--follow needs --recurring")
    if args.recurring and (not args.direct or args.inline):
        parser.error("--recurring needs the direct plan without the inline experiment")
    if args.audit_misses and (not (args.direct or args.mixed) or args.last != 4000):
        parser.error("--audit-misses needs a 4000-update direct or mixed recording")
    if (args.direct or args.mixed) and not args.both_partners:
        parser.error("direct and mixed layouts need --both-partners")
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
    from romd_blk import pack
    with args.image.open("rb") as iso:
        files = directory(iso)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            iso.seek((a-150)*2048)
            return iso.read((b-a)*2048)
        data, romg = get("ROMD.BIN"), get("ROMG.BIN")
        tables = checked_tables(romg, (991, 194, 458, 880))
    if args.both_partners:
        from match_reads import matched_trace
        match = dict(roster=[18, 36, 38, 40], stage=3)
        training = [matched_trace(lambda f: (Path(p)/f).read_bytes(), int(n), match)
                    for p, n in args.train]
    else:
        training = [trace(lambda f: (Path(p)/f).read_bytes(), int(n)) for p, n in args.train]
    trained = chosen = select(tables, training)
    if args.direct or args.mixed:
        from dual_partner import direct
        stage, chosen = direct(romg, data, chosen, training, mixed=args.mixed)
        if args.recurring:
            from recurring_fills import check_training, extend, follow_on
            from stage_transfer import window
            check_training(lambda f, p=Path(p): (p/f).read_bytes() for p, _ in args.train)
            window(lambda f: (args.trial/f).read_bytes(), layout="follow" if args.follow else "recurring")
            readers = [lambda f, p=p: (p/f).read_bytes() for p in args.recurring]
            if args.follow:
                mapped = set(stage).union(*tables[:3])
                chosen = follow_on(readers, chosen, mapped, trained, data, pack)
            else:
                chosen = extend(readers, chosen)
    elif args.both_partners:
        from dual_partner import choose
        _, chosen = choose(romg, data, chosen)
    result = replay(lambda f: (args.trial/f).read_bytes(), args.last, data, chosen,
                    packed_groups(data, chosen, pack), args.library.resolve(),
                    args.wide or args.both_partners, args.verify_front, args.window, args.both_partners)
    if args.both_partners:
        from dual_partner import verify_ownership
        result["ownership"] = verify_ownership(lambda f: (args.trial/f).read_bytes(), args.last)
    if args.audit_misses:
        from partner_preload import catalog, verify
        from reader_coverage import audit
        def read(name):
            return (args.trial/name).read_bytes()
        verify(romg, data, trained, read, args.last,
               direct_histories=training, mixed=args.mixed)
        result["demand"] = audit(read, catalog(romg)[0], stage, chosen)
    if args.inline:
        from reader_coverage import consumed
        result["inline"] = consumed((args.trial/"sparse85.tsv").read_bytes(),
                                    (args.trial/"inline106.tsv").read_bytes())
    print(json.dumps(result, indent=2))
