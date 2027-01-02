"""Keep both ends of short game reads together in the stage 3 preload."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from compare import require
from granule_plan import check_table, inventory, runs
from granule_profile import checked_tables, requests


def crossings(data):
    """One representative per starting key and access class is sufficient."""
    edges = set()
    for line in data.splitlines():
        row = line.split()
        require(len(row) >= 3, "Short probe record")
        if row[2] != b"key":
            continue
        require(len(row) == 6, "Malformed key record")
        address, length = map(int, row[3:5])
        require(length > 0 and 0 <= address < address + length <= 4194304,
                "Invalid game read")
        if length <= 64 and address % 64 + length > 64:
            edges.add(address // 64)
    require(edges, "Missing crossing observations")
    return edges


def groups(edges):
    """Each edge joins its key to the following key, including across pages."""
    linked = {}
    for chain in runs(sorted(edges)):
        require(0 <= chain[0] and chain[-1] < 65535, "Invalid boundary")
        span = chain + (chain[-1] + 1,)
        linked.update(dict.fromkeys(span, span))
    return linked


def choose(earlier, stage, calls, edges, page_limit):
    owners, removable = inventory(earlier, stage)
    retired = {k for group in removable for k in group}
    original = set(owners) | set(stage)
    pages = {k // 64 for k in original}
    require(len(pages) <= page_limit, "Too many existing pages")
    linked = groups(edges)
    scores = Counter()
    for address, length, wait in calls:
        require(0 <= address < address + length <= 4194304 and 0 < length <= 64 and wait >= 0,
                "Invalid request")
        key = address // 64
        span = linked.get(key, (key,))
        require((address + length - 1) // 64 <= span[-1], "Unrecorded boundary")
        if original.isdisjoint(span) and 0x5500 not in span:
            scores[span] += wait + 1
    added = set()
    for span in sorted(scores, key=lambda s: (-Fraction(scores[s], len(s)), s)):
        new_pages = {k // 64 for k in span} - pages
        if len(added) + len(span) > len(retired) or len(pages) + len(new_pages) > page_limit:
            continue
        pages.update(new_pages)
        added.update(span)
    require(len(added) == len(retired), "Incomplete whole-run replacement")
    result = sorted((set(stage) - retired) | added)
    check_table(result)
    require(len(stage) == len(result) and original <= set(result) | set(owners),
            "Lost a required key")
    return result


def coverage(calls, edges, added):
    matched = [wait for address, length, wait in calls
               if address // 64 in added and (address + length - 1) // 64 in added]
    return dict(eligible=len(calls), covered=len(matched), wait_exposure=sum(matched),
                split_edges=sum((k in added) != (k + 1 in added) for k in edges))


def summarize(romg, read, last=4000):
    *earlier, stage = checked_tables(romg, (991, 194, 458, 880))
    require([len(t) for t in earlier + [stage]] == [159, 413, 2761, 484], "Wrong tables")
    calls, skipped = requests(read, last)
    edges = crossings(read("gran67.tsv"))
    keys = choose(earlier, stage, calls, edges, 295)
    added = set(keys) - set(stage)
    result = coverage(calls, edges, added)
    result.update(skipped=skipped, edges=len(edges), added=len(added),
                  pages=len({k // 64 for t in earlier + [keys] for k in t}))
    return keys, result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training", type=Path)
    parser.add_argument("romg", type=Path)
    args = parser.parse_args()
    _, summary = summarize(args.romg.read_bytes(), lambda f: (args.training / f).read_bytes())
    print(json.dumps(summary, indent=2))
