"""Account for uncovered Trial 4 reads. Repacking is a hindsight cost only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from compare import picture_changes, requests, require, step_records
from drive_overlap import directory
from granule_budget import packed_groups
from granule_profile import checked_tables, requests as check_fills
from sparse_replay import bank, select, trace


def classify(chosen, addr, size):
    require(0 < size <= 64 and 0 <= addr <= 4194304-size, "Bad request")
    keys = set(range(addr//64, (addr+size+63)//64))
    require(0x5500 not in keys, "Reserved key")
    if keys - chosen:
        return "uncovered", keys - chosen
    return ("covered_split" if len(keys) > 1 else "covered"), set()


def audit(read, last, chosen, cost):
    fields, _ = step_records(read("step.tsv"), last)
    begin, end = fields[5], fields[4000]
    pictures = picture_changes(read("visible.bin"), begin, end)
    require(len(pictures) > 1, "Too few picture changes")
    gap, left, right = max((b-a, a, b) for a, b in zip(pictures, pictures[1:]))
    check_fills(read, last)
    answers = [tuple(map(int, line.split()[:5])) for line in read("answers.tsv").splitlines()
               if int(line.split()[0]) >= fields[0]]
    calls = [tuple(map(int, row[:2]+row[3:])) for line in read("gran67.tsv").splitlines()
             if (row := line.split())[2] == b"fill"]
    ranks = requests(read("ranks.bin"), fields[0], 2**32)
    loads = [(key, hit) for key, hit, active in ranks if active and key[2] != 4160]
    reads = []
    for line in read("ldchk.tsv").splitlines():
        row = line.split()
        require(len(row) == 9 and row[7] == b"same", "Unchecked read")
        if row[3] == b"ROMD.BIN":
            reads.append((int(row[0]), int(row[5]), int(row[6])))
    missing, worst, used = set(), set(), set()
    counts, widths = Counter(), Counter()
    transferred = 0
    for call, answer, (key, hit) in zip(calls, answers, loads, strict=True):
        lo, hi, *identity = answer
        require(tuple(identity) == key, "Cache record disagrees with fill")
        if hit or not begin <= lo < end:
            continue
        field, step, page, unit, _, length, _, start, addr, size = call[:10]
        origin = page*4096+unit*64
        if not (0 < start <= field and (origin <= addr < origin+length or
                (addr >> 12)+1 == page and addr+size > origin)):
            counts["unattributed"] += 1
            continue
        kind, extra = classify(chosen, addr, size)
        counts[f"{kind}_{size}"] += 1
        missing.update(extra)
        if lo < right and hi > left:
            matches = [i for i, (f, _, _) in enumerate(reads) if lo <= f <= hi]
            require(len(matches) == 1 and matches[0] not in used, "Ambiguous data transfer")
            used.add(matches[0])
            _, sectors, size_bytes = reads[matches[0]]
            require(sectors > 0 and sectors*2048 == size_bytes, "Bad transfer size")
            transferred += size_bytes
            widths[size] += 1
            worst.update(extra)
    return dict(bank=cost(chosen), small_misses=dict(counts), missing_keys=len(missing),
                with_missing=cost(chosen | missing),
                longest=dict(fields=gap, widths=dict(widths), transferred=transferred,
                             missing_keys=len(worst), with_missing=cost(chosen | worst)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--train", nargs=2, action="append", required=True, metavar=("DIR", "LAST"))
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
    from romd_blk import pack
    with args.image.open("rb") as iso:
        files = directory(iso)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            iso.seek((a-150)*2048)
            return iso.read((b-a)*2048)
        data, tables = get("ROMD.BIN"), checked_tables(get("ROMG.BIN"), (991, 194, 458, 880))
    training = [trace(lambda f: (Path(p)/f).read_bytes(), int(n)) for p, n in args.train]
    def cost(keys):
        pages, used = bank(packed_groups(data, keys, pack), "tail")
        return dict(keys=len(keys), packed=used, payload_pages=len(pages)-2)
    print(json.dumps(audit(lambda f: (args.trial/f).read_bytes(), args.last,
                           select(tables, training), cost), indent=2))
