"""Compare observed game-data requests to the selected team's preload tables."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require
from drive_overlap import directory
from partner_preload import catalog, cold
from sparse_replay import select, trace


def membership(tables, plan, recording):
    """Count overlapping catalog labels without assigning a key to a single owner."""
    a, b, c, d = plan["roster"]
    roles = {"common": set(tables[63]), "point": set(tables[a]) | set(tables[c]),
             "partner": set(tables[b]) | set(tables[d]), "stage": set(tables[48+plan["stage"]])}
    seen, _, fills, _ = recording

    def label(key):
        return "+".join(name for name, keys in roles.items() if key in keys) or "outside"

    def request(address, size):
        # Check both halves before assigning one label to a crossing request.
        labels = {label(k) for k in range(address//64, (address+size+63)//64)}
        return labels.pop() if len(labels) == 1 else "mixed"

    return dict(keys=Counter(map(label, seen)), fills=Counter(request(a, n) for a, n in fills))


def classify(tables, plan, recording, supplements=None):
    """Count unique keys and full requests independently of placement and cache order."""
    seen, _, fills, excluded = recording
    original = set().union(*(tables[i] for i in plan["loaded"]))
    lineup = original.union(*(tables[i] for i in plan["skipped"]))
    catalogued = set().union(*tables.values())

    def outside(keys):
        return sum(any(k not in keys for k in range(a//64, (a+n+63)//64)) for a, n in fills)

    result = dict(observed=len(seen), eligible=len(fills), excluded=excluded,
                  loaded=len(seen & original), skipped_only=len(seen & (lineup-original)),
                  other_entries=len(seen & (catalogued-lineup)), unlisted=len(seen-catalogued),
                  outside_lineup=outside(lineup))
    for name, extra in (supplements or {}).items():
        remaining = seen-original-extra
        result[name] = dict(supplement_keys=len(extra), outside_supplement=outside(extra),
                            uncovered_keys=len(remaining), from_skipped=len(remaining & lineup),
                            other_entries=len(remaining & (catalogued-lineup)),
                            unlisted=len(remaining-catalogued))
    return result


def matched_trace(read, last, plan):
    opening = read("ram0.bin")
    require(len(opening) == 65536 and
            struct.unpack_from(">4H", opening, 0x40b0) == tuple(plan["roster"]),
            "Opening roster differs")
    require(opening[0x4113] == plan["stage"], "Opening stage differs")
    return trace(read, last)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--roster", type=int, nargs=4, required=True)
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--check", nargs=2, action="append", required=True, metavar=("DIR", "LAST"))
    parser.add_argument("--train", type=Path, nargs=3, help="stage 3 diagnostic only")
    args = parser.parse_args()
    with args.image.open("rb") as iso:
        files = directory(iso)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            iso.seek((a-150)*2048)
            return iso.read((b-a)*2048)
        romg = get("ROMG.BIN")
        tables, lengths = catalog(romg)
        plan = cold(tables, lengths, args.roster, args.stage)
        extras = {}
        if args.train:
            from dual_partner import choose, direct
            require(args.roster == [18, 36, 38, 40] and args.stage == 3, "Wrong training matchup")
            histories = [matched_trace(lambda f: (d/f).read_bytes(), n, plan)
                         for d, n in zip(args.train, (4000, 4000, 4100), strict=True)]
            loaded = [tables[i] for i in plan["loaded"]]
            bank = select(loaded, histories)
            data = get("ROMD.BIN")
            stage, both = choose(romg, data, bank)
            mapped, _ = direct(romg, data, bank, histories)
            mixed, _ = direct(romg, data, bank, histories, mixed=True)
            first = set(stage)-set().union(*loaded)
            extras = dict(wide=bank, one=bank | first, both=both | first,
                          partner_slots=first, frequent_slots=set(mapped)-set().union(*loaded),
                          mixed_slots=set(mixed)-set().union(*loaded))
    checks = []
    for d, n in args.check:
        recording = matched_trace(lambda f: (Path(d)/f).read_bytes(), int(n), plan)
        report = classify(tables, plan, recording, extras)
        report["membership"] = membership(tables, plan, recording)
        checks.append(report)
    print(json.dumps(dict(plan=plan, checks=checks), indent=2))
