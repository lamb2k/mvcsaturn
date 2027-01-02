"""M17 host planner for confirmed opening RAM. Unknown matches use ordinary loads.

No disc edits. Selection does not read controller logs or require training data.
Optional replay reconstructs the two frozen game-data layouts separately.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import struct
import sys

from compare import require
from drive_overlap import directory
from granule_budget import packed_groups
from granule_profile import checked_tables
import match_prediction as prediction
from match_stalls import plan
from match_transfer import digest
from match_working_set import combined_layout, working_set
from partner_preload import catalog
from sparse_replay import bank, trace
from stage_transfer import LAYOUTS, window


@dataclass(frozen=True)
class Profile:
    layout: str
    keys: int
    packed_bytes: int
    mapped_pages: int
    fingerprints: tuple


COMBINED = Profile("combined", 2283, 83948, 290, (
    "8edcdbf619a6ee9a613c43633d0554f4369003ef99312b35aa1e909ef1c5b835",
    "d777233902306c82bbbae59901d70ac9cc49d848de4a8c5e806d9e5eeddce410"))
OPENING = Profile("opening_run", 1753, 67768, 294, prediction.VARIANTS["opening_run"])

# P1 lead and partner, P2 lead and partner, ordered assists, zero-based stage.
PROFILES = {
    ((18, 36, 38, 40), (16, 56), 3): COMBINED,
    ((18, 36, 38, 2), (16, 56), 3): OPENING,
}


def identity(ram):
    require(len(ram) == 65536, "Incomplete opening RAM")
    return struct.unpack_from(">4H", ram, 0x40b0), struct.unpack_from(">2H", ram, 0x40d8), ram[0x4113]


def select(ram):
    """Candidate only. Recheck on selection change and before stage substitution."""
    return PROFILES.get(identity(ram))


def admit(ram, profile, registered, top, stage_entry, free_pool, free_arena):
    """Additional pre-read checks, never a substitute for the loader's ownership checks.

    registered is the ordered list of entries already loaded. free_pool is the
    set of pool indices verified free of owners and saved programs. free_arena
    is bytes available above top, including the pending stage.
    """
    return (profile is not None and select(ram) == profile and tuple(registered) == (63, 18, 38)
            and top == 220160 and stage_entry == 51 and free_arena >= 274432-top
            and set(range(620, 638)).issubset(free_pool))


def verify_delivery(read):
    """Audit the unmodified game-data profiles, excluding sound/tile variants."""
    profile = select(read("ram0.bin"))
    require(profile is not None, "Unexpected bank on a stock match")
    return window(read, layout=profile.layout)


def verify(profile, tables, keys, data, pack):
    """Check membership, all entry padding, direct mapping and reader scratch."""
    require(profile in PROFILES.values() and len(tables) == 4 and len(tables[-1]) == 484,
            "Wrong stage shape")
    require((digest(tables[-1]), digest(sorted(keys))) == profile.fingerprints,
            "Different precomputed layout")
    count = len({k//64 for t in tables for k in t})
    pages, used = bank(packed_groups(data, keys, pack), "shared", reserve_pages=21)
    require((len(keys), used, count) == (profile.keys, profile.packed_bytes, profile.mapped_pages)
            and used <= 21*4096-2048 and count <= 294 and len(pages) == 23
            and tuple(n for _, n, _ in LAYOUTS[profile.layout]) == (16, 35, 7),
            "Different stage budget")
    return tables, keys


def rebuild(profile, romg, romd, readers, pack):
    """Offline only. Training follows the old models' order, never the query."""
    pack = lru_cache(None)(pack)
    earlier = checked_tables(romg, (991, 194, 458))
    if profile == COMBINED:
        require(len(readers) == 9, "Expected nine combined controls")
        base = plan(romg, romd, readers[:3])
        stage, keys, _, _ = combined_layout(romg, romd, base, readers[3:], pack)
    else:
        require(profile == OPENING and len(readers) == 4, "Expected four opening controls")
        runs = [prediction.run(read, *expected) for read, expected in
                zip(readers, (*prediction.CONTROLS, (40, 3, 65000)), strict=True)]
        histories = [(r["keys"], r["samples"], r["fills"], {}) for r in runs]
        tables, _ = catalog(romg)
        original, _, _, _ = prediction.place(earlier, tables[51], romd, histories[:3], pack)
        stage = prediction.stage_slots(original[-1], profile.layout)
        histories = prediction.filter_stage(tables, histories)
        keys = working_set(earlier+[stage], set(), histories)
    return verify(profile, earlier+[stage], keys, romd, pack)


def coverage(model, history):
    """Unique observed keys and ranges. Count split reads separately from hits."""
    tables, keys = model
    observed, samples, fills, _ = history
    source = prediction.location(tables, keys)
    ranges = set(samples).union(fills)
    return dict(keys=len(observed), uncovered=len(observed-set().union(*tables)-keys),
                ranges=len(ranges), sources=dict(Counter(map(source, ranges))))


def report(read, models=None, last=4000):
    ram = read("ram0.bin")
    profile = select(ram)
    result = dict(identity=identity(ram), layout=profile.layout if profile else "stock")
    if profile:
        result.update(keys=profile.keys, packed_bytes=profile.packed_bytes,
                      mapped_pages=profile.mapped_pages)
    if models and profile:
        history = trace(read, last)
        result["coverage"] = coverage(models[profile], history)
        # Never use alternatives to choose a profile. These are negative controls.
        result["counterfactual"] = {p.layout: coverage(m, history)
                                    for p, m in models.items() if p != profile}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="+", type=Path, help="expanded recording directories")
    parser.add_argument("--image", type=Path)
    parser.add_argument("--combined", nargs=9, type=Path, metavar="DIR",
                        help="controls 311 312 331 349 370 372 394 470 472, in order")
    parser.add_argument("--opening", nargs=4, type=Path, metavar="DIR",
                        help="controls 394 401 406 479, in order")
    parser.add_argument("--delivery", action="store_true",
                        help="verify the three recorded transfers on plain game-data profiles")
    args = parser.parse_args()

    def reader(path):
        return lambda name: (path/name).read_bytes()

    models = {}
    if args.image or args.combined or args.opening:
        if not (args.image and args.combined and args.opening):
            parser.error("Replay requires --image, --combined and --opening together")
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
        from romd_blk import pack
        with args.image.open("rb") as image:
            files = directory(image)

            def extract(name):
                (a, b), = [(lo, hi) for lo, hi, label in files if label == name]
                image.seek((a-150)*2048)
                return image.read((b-a)*2048)

            romg, romd = extract("ROMG.BIN"), extract("ROMD.BIN")
        for profile, paths in ((COMBINED, args.combined), (OPENING, args.opening)):
            models[profile] = rebuild(profile, romg, romd, list(map(reader, paths)), pack)
    rows = []
    for path in args.recordings:
        read = reader(path)
        row = report(read, models)
        if args.delivery:
            row["delivery"] = verify_delivery(read)
        rows.append(row)
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
