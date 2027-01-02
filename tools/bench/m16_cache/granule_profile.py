"""Audit a Trial 4 game-data profile and reproduce a fixed-size key selection."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require, step_records
from granule_plan import check_table, inventory, plan


def table(romg, sector):
    """Read a list of numeric keys from one original ROMG table."""
    base = sector * 2048
    require(0 <= base <= len(romg) - 8, "Missing table header")
    count, zero, start = struct.unpack_from(">HHI", romg, base)
    require(zero == 0 and start == (8 + 2 * count + 63) & ~63
            and base + start + 64 * count <= len(romg), "Bad table layout")
    keys = list(struct.unpack_from(f">{count}H", romg, base + 8))
    check_table(keys)
    return keys


def checked_tables(romg, sectors):
    """Verify that every repeated key resolves to the same 64 bytes."""
    seen = {}
    tables = []
    for sector in sectors:
        keys = table(romg, sector)
        start = sector * 2048 + struct.unpack_from(">I", romg, sector * 2048 + 4)[0]
        for i, key in enumerate(keys):
            data = romg[start + i * 64:start + (i + 1) * 64]
            require(seen.setdefault(key, data) == data, "Conflicting bytes for repeated key")
        tables.append(keys)
    return tables


def fill_ranks(raw, first, stop):
    from compare import PUT, RECORD, requests as cache_calls
    count, tail = divmod(len(raw), 2*RECORD)
    if tail == RECORD:
        # A capture can end on entry to the next store. It cannot supply a
        # load result. Never discard a partial load or an in-window store.
        index, field, _, op = struct.unpack_from(">4I", raw, len(raw)-RECORD)
        require(index == count+1 and field == stop and op == PUT, "Unpaired cache operation")
        raw = raw[:-RECORD]
    return [(key, hit) for key, hit, active in cache_calls(raw, first, 2**32)
            if active and key[2] != 4160]


def requests(read, last, *, before=None, misses_only=False, intervals=False):
    fields, _ = step_records(read("step.tsv"), last)
    answers = []
    for line in read("answers.tsv").splitlines():
        row = line.split()
        require(len(row) >= 6 and row[5] == b"same", "Unverified fill")
        if int(row[0]) >= fields[0]:
            answers.append(tuple(map(int, row[:5])))
    calls = []
    for line in read("gran67.tsv").splitlines():
        row = line.split()
        require(len(row) >= 3 and row[2] in (b"fill", b"key", b"enter"), "Unknown event")
        if row[2] == b"fill":
            require(len(row) == 20, "Short call")
            calls.append(tuple(map(int, row[:2] + row[3:])))
    require(calls and len(calls) == len(answers), "Unpaired fills")
    if misses_only:
        ranks = fill_ranks(read("ranks.bin"), fields[0], fields[-1])
        require(len(ranks) == len(calls), "Incomplete cache history")
    eligible = []
    rejected = Counter()
    for i, (call, answer) in enumerate(zip(calls, answers), 1):
        field, step, page, unit, slot, length, site, begin, address, size = call[:10]
        lo, hi, sector, offset, count = answer
        require(call[-1] == i and 1 <= step <= last + 1 and field <= lo <= hi
                and 0 <= page < 1024 and 0 <= unit < 64
                and (3 * page + unit // 32, unit % 32 * 64, length) == (sector, offset, count),
                "Call and loader answer disagree")
        origin = page * 4096 + unit * 64
        if misses_only:
            key, hit = ranks[i-1]
            require(key == (sector, offset, count), "Different cache request")
            if hit:
                rejected["cache_hit"] += 1
                continue
        if before is not None and field >= before:
            rejected["after_window"] += 1
        elif step - 1 < 5:
            rejected["opening"] += 1
        elif not (0 < begin <= field and 0 < size <= 64 and 0 <= address < address + size <= 4194304
                  and (origin <= address < origin + length
                       or (address >> 12) + 1 == page and address + size > origin)):
            rejected["boundary_or_unattributed"] += 1
        elif address // 64 <= 0x5500 <= (address + size - 1) // 64:
            rejected["title"] += 1
        else:
            eligible.append((address, size, lo, hi) if intervals else (address, size, hi-lo))
    return eligible, rejected


def summarize(romg, read, last=4000):
    *earlier, stage = checked_tables(romg, (991, 194, 458, 880))
    require([len(t) for t in earlier + [stage]] == [159, 413, 2761, 484], "Wrong matchup tables")
    owners, groups = inventory(earlier, stage)
    calls, skipped = requests(read, last)
    result = plan(earlier, stage, calls, 295)
    added = set(result) - set(stage)
    return result, dict(eligible=len(calls), skipped=skipped, duplicate=len(set(stage) & owners.keys()),
                        replaceable=sum(map(len, groups)), added=len(added),
                        pages=len({k // 64 for k in owners.keys() | set(result)}),
                        covered=sum(set(range(a // 64, (a + n - 1) // 64 + 1)) <= added
                                    for a, n, wait in calls))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training", type=Path)
    parser.add_argument("romg", type=Path)
    args = parser.parse_args()
    _, summary = summarize(args.romg.read_bytes(), lambda f: (args.training / f).read_bytes())
    print(json.dumps(summary, indent=2))
