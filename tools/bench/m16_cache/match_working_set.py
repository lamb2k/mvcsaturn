"""Host-only six-input working set for the existing 21-page M16 reader."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from compare import require, step_records
from drive_overlap import directory
from granule_budget import packed_groups
from granule_profile import checked_tables
from match_reads import matched_trace
from match_stalls import plan
from partner_preload import check_origin
from sparse_replay import Reader, bank, check, select
from sparse_trial import returns

ORIGINS = (3948, 23000, 30200)


def working_set(tables, original, histories):
    """Remove unobserved partner guesses. Preserve both halves of a crossing."""
    where = {k: (t, i) for t, table in enumerate(tables) for i, k in enumerate(table)}
    chosen = select(tables, histories) - (where.keys() - original)
    for _, samples, fills, _ in histories:
        for address, size in samples + fills:
            require(0 < size <= 64 and 0 <= address <= 4194304-size, "Bad match read")
            lo, hi = address//64, (address+size-1)//64
            if lo == hi:
                continue
            if lo in where and where.get(hi) == (where[lo][0], where[lo][1]+1):
                continue
            chosen.update((lo, hi))
    require(0x5500 not in chosen, "Title collision")
    return chosen


def build(romg, romd, training, additional):
    return expand(romg, plan(romg, romd, training), additional)


def expand(romg, profile, additional):
    # Keep the direct mappings tied to the original three inputs.
    base, _, stage, old = profile
    histories = list(base)
    lineup = dict(roster=[18, 36, 38, 40], stage=3)
    for origin, read in zip(ORIGINS, additional, strict=True):
        check_origin(step_records(read("step.tsv"), 4000)[1], origin)
        histories.append(matched_trace(read, 4000, lineup))
    tables = checked_tables(romg, (991, 194, 458)) + [stage]
    return old, working_set(tables, old, histories)


def preflight(romg, romd, stage, old, chosen, pack, module):
    """Rebuild both expected constants before running the stage loader."""
    import struct
    from delivery_plan import segments, stage_sum
    from dual_partner import install
    from granule_budget import unit
    from partner_preload import loader_sum
    from stage_transfer import WORKING_SET, SLICES
    table = bytearray(romg[880*2048:896*2048])
    require(loader_sum(table) == b"d4cc290ff0356fcd", "Wrong original stage")
    struct.pack_into(">484H", table, 8, *stage)
    table[1024:32000] = b"".join(unit(romd, k) for k in stage)
    values = []
    for keys, expected in ((old, SLICES), (chosen, WORKING_SET)):
        pages, _ = bank(packed_groups(romd, keys, pack), "shared", reserve_pages=21)
        data = install(pages, module)
        for part, (_, count, checksum) in zip(segments(table, data), expected, strict=True):
            require(len(part) == count*2048 and loader_sum(part) == checksum, "Unexpected stage bytes")
        values.append(stage_sum(table, data))
    return values


def replay(read, origin, romd, old, chosen, blocks, library):
    """Count recorded dispatches only. A different reader changes later fills."""
    check_origin(step_records(read("step.tsv"), 4000)[1], origin)
    raw = read("sparse85.tsv")
    returns(raw, 4000, helpers=True, split=read("split88.tsv"))
    pages, _ = bank(blocks, "shared", reserve_pages=21)
    reader = Reader(library, pages)
    counts = Counter()
    for line in raw.splitlines()[1:]:
        row = line.split()
        if int(row[1]) > 4000:
            break
        addr, size = map(int, row[4:6])
        needed = set(range(addr//64, (addr+size+63)//64))
        hit = row[2] == b"hit"
        require(hit == (needed <= old), "Old dispatch disagrees")
        served = check(reader, romd, chosen, addr, size, 0)
        counts[("retained" if hit else "added") if served else ("lost" if hit else "miss")] += 1
    return dict(origin=origin, counts=counts)


def restore_groups(romd, chosen, old, pack):
    """Fill remaining space with whole groups ranked by extra keys per byte."""
    from collections import defaultdict
    from functools import lru_cache

    @lru_cache(None)
    def encode(raw):
        result = pack(raw)
        return result if len(result) < len(raw) else raw

    def cost(row):
        return 10 + ((len(row[2])+3) & ~3) if row else 0

    def groups(keys):
        return {row[0]: row for row in packed_groups(romd, keys, encode)}

    def fits(rows):
        try:
            bank(rows.values(), "shared", reserve_pages=21)
        except ValueError as exc:
            if str(exc) not in ("Last payload page has no room for scratch",
                                "Invalid page reservation"):
                raise
            return False
        return True

    live, full = groups(chosen), groups(chosen | old)
    require(fits(live), "Working set too large")
    extra = defaultdict(set)
    for key in old - chosen:
        extra[key//32].add(key)

    def rank(group):
        added = cost(full[group])-cost(live.get(group))
        return added/len(extra[group]), group

    result = set(chosen)
    for group in sorted(extra, key=rank):
        attempt = dict(live)
        attempt[group] = full[group]
        if fits(attempt):
            live = attempt
            result.update(extra[group])
    return result


def rotations(romg, romd, profile, stock, recorded, pack):
    """Omit each additional input in turn. Never change the three placement histories."""
    from recurring_fills import history
    base, _, stage, old = profile
    tables = checked_tables(romg, (991, 194, 458)) + [stage]
    active = set().union(*tables)
    lineup = dict(roster=[18, 36, 38, 40], stage=3)
    extra = {}
    for origin, read in zip((*ORIGINS, 39600), stock, strict=True):
        check_origin(step_records(read("step.tsv"), 4000)[1], origin)
        extra[origin] = matched_trace(read, 4000, lineup)
    trials = []
    for (origin, sample), read in zip(extra.items(), recorded, strict=True):
        chosen = working_set(tables, old, base+[v for k, v in extra.items() if k != origin])
        _, packed = bank(packed_groups(romd, chosen, pack), "shared", reserve_pages=21)
        restored = restore_groups(romd, chosen, old, pack)
        _, filled = bank(packed_groups(romd, restored, pack), "shared", reserve_pages=21)
        _, triggers = history(read, old, origin)
        hit_loss = still = 0
        for line in read("sparse85.tsv").splitlines()[1:]:
            row = line.split()
            if row[2] == b"hit" and int(row[1]) <= 4000:
                addr, n = map(int, row[4:6])
                hit_loss += any(k not in chosen for k in range(addr//64, (addr+n+63)//64))
                still += any(k not in restored for k in range(addr//64, (addr+n+63)//64))
        trials.append(dict(omitted=origin, selected=len(chosen), packed=packed,
                           triggers=len(triggers), covered=sum(need <= chosen for *_, need in triggers),
                           missing_keys=len(sample[0]-active-chosen),
                           displaced_keys=len((old-chosen) & (sample[0]-active)),
                           exposed_dispatches=hit_loss, restored_size=filled,
                           still_displaced=len((old-restored) & (sample[0]-active)),
                           still_exposed=still))
    return trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--module", type=Path, help="check expected loader sums against the SH-2 module")
    parser.add_argument("--training", type=Path, nargs=6, required=True)
    parser.add_argument("--dispatch", type=Path, nargs=4, required=True)
    parser.add_argument("--rotate", type=Path, metavar="STOCK39600",
                        help="omit each of the four extra inputs from selection in turn")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
    from romd_blk import pack

    def reader(path):
        return lambda name: (path/name).read_bytes()

    with args.image.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(lo, hi) for lo, hi, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        romg, romd = get("ROMG.BIN"), get("ROMD.BIN")
    training = [reader(p) for p in args.training]
    profile = plan(romg, romd, training[:3])
    old, chosen = expand(romg, profile, training[3:])
    sums = None
    if args.module:
        values = preflight(romg, romd, profile[2], old, chosen, pack, args.module.read_bytes())
        sums = [f"0x{n:08x}" for n in values]
    blocks = packed_groups(romd, chosen, pack)
    pages, used = bank(blocks, "shared", reserve_pages=21)
    library = args.library.resolve()
    probe = Reader(library, pages)
    for key in range(65536):
        check(probe, romd, chosen, key*64, 64, 0)
    require(probe.get(min(chosen)*64, 1, 1) is None, "IRQ admitted")
    trials = [replay(reader(path), origin, romd, old, chosen, blocks, library)
              for path, origin in zip(args.dispatch, (*ORIGINS, 39600), strict=True)]
    rotation = None
    if args.rotate:
        rotation = rotations(romg, romd, profile, training[3:]+[reader(args.rotate)],
                             [reader(p) for p in args.dispatch], pack)
    print(json.dumps(dict(old=len(old), selected=len(chosen), removed=len(old-chosen),
                          added=len(chosen-old), groups=len(blocks), packed=used, trials=trials,
                          stage_checks=sums, rotations=rotation),
                     indent=2))


if __name__ == "__main__":
    main()
