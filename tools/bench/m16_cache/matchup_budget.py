"""Size the original Trial 4 matchup tables without generating any data files."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from drive_overlap import directory
from partner_preload import ARENA, LIMIT, PARTNERS, catalog, cold


def catalog_budget(tables, lengths):
    """Count distinct four-entry sets, independent of ordering or selection legality."""
    masks = {k: sum(1 << i for i in v) for k, v in tables.items()}
    page_masks = {k: sum(1 << i for i in {key//64 for key in v}) for k, v in tables.items()}
    totals = {}
    for fighters in combinations(range(2, 46, 2), 4):
        alts = sum(k in PARTNERS for k in fighters)
        row = totals.setdefault(alts, Counter())
        keys = masks[63]
        pages = page_masks[63]
        used = lengths[63]
        for fighter in fighters:
            keys |= masks[fighter]
            pages |= page_masks[fighter]
            used += lengths[fighter]
        for stage in range(48, 58):
            row["sets"] += 1
            count = (keys | masks[stage]).bit_count()
            index = (pages | page_masks[stage]).bit_count()
            compact = ((8+2*count+63) & ~63)+64*count
            if used+lengths[stage] <= ARENA and index <= LIMIT:
                row["fits"] += 1
            elif compact <= ARENA and index <= LIMIT:
                row["dedup_only"] += 1
            else:
                row["over"] += 1
            if index > LIMIT:
                row["index_over"] += 1
            if compact > ARENA:
                row["bytes_over"] += 1
    return totals


def shared_only(tables):
    """Hypothetical minimum for the intersection policy. Omits real moves."""
    common = dict(tables)
    for entry, base in PARTNERS.items():
        common[entry] = set(tables[entry]).intersection(tables[base])
    lengths = {k: ((8+2*len(v)+63) & ~63)+64*len(v) for k, v in common.items()}
    return common, lengths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    with args.image.open("rb") as iso:
        (a, b), = [(a, b) for a, b, name in directory(iso) if name == "ROMG.BIN"]
        iso.seek((a-150)*2048)
        tables, lengths = catalog(iso.read((b-a)*2048))
    shared, sizes = shared_only(tables)
    print(json.dumps(dict(full=catalog_budget(tables, lengths),
                          partial=catalog_budget(shared, sizes),
                          alternate_keys={k: (len(tables[k]), len(shared[k])) for k in PARTNERS},
                          partial_stage_three=cold(shared, sizes, [18, 36, 38, 40], 3)), indent=2))
