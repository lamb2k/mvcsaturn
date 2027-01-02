"""Choose additional stage data without changing which slots open new page tables."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from compare import require
from granule_plan import inventory, runs
from granule_profile import checked_tables, requests
from granule_spans import coverage, crossings, groups


def activations(earlier, stage):
    seen = {k // 64 for table in earlier for k in table}
    result = []
    for slot, key in enumerate(stage):
        page = key // 64
        if page not in seen:
            result.append((slot, page))
            seen.add(page)
    return result


def opening(data, through=160):
    seen = set()
    for line in data.splitlines():
        row = line.split()
        require(len(row) >= 3, "Short event")
        if row[2] != b"key" or int(row[1]) > through + 1:
            continue
        require(len(row) == 6 and int(row[1]) >= 1, "Invalid key event")
        address, length = map(int, row[3:5])
        require(0 <= address < address + length <= 4194304, "Invalid opening read")
        seen.update(range(address // 64, (address + length - 1) // 64 + 1))
    require(seen, "Missing opening observations")
    return seen


def choose(earlier, stage, histories, edges, protected):
    """Fill consecutive empty slots with whole chains from already indexed pages."""
    owners, redundant = inventory(earlier, stage)
    retired = {k for group in redundant for k in group}
    holes = list(runs([i for i, key in enumerate(stage) if key in retired]))
    pages = {k // 64 for k in owners}
    blocked = set(owners) | set(stage) | set(protected) | {0x5500}
    chains = groups(edges)
    scores = Counter()
    for calls in histories:
        require(calls, "Missing training requests")
        for a, n, wait in calls:
            require(0 <= a < a + n <= 4194304 and 0 < n <= 64 and wait >= 0,
                    "Invalid training request")
            span = chains.get(a // 64, (a // 64,))
            require((a + n - 1) // 64 <= span[-1], "Unobserved boundary")
            if blocked.isdisjoint(span) and all(k // 64 in pages for k in span):
                scores[span] += Fraction(wait + 1, len(calls) * len(span))
    result = stage.copy()
    # Best fit preserves the largest hole for long chains. Break ties by slot.
    for span in sorted(scores, key=lambda s: (-scores[s], s)):
        choices = [(len(h), h[0], idx) for idx, h in enumerate(holes) if len(h) >= len(span)]
        if not choices:
            continue
        _, start, i = min(choices)
        result[start:start + len(span)] = span
        holes[i] = holes[i][len(span):]
        if not any(holes):
            break
    require(retired and not any(holes), "Unable to fill all redundant slots with whole chains")
    require(len(set(result)) == len(stage) and set(stage) <= set(result) | set(owners),
            "Missing or duplicate key")
    require(activations(earlier, result) == activations(earlier, stage),
            "Changed page allocation")
    return result


def summarize(romg, sources):
    *earlier, stage = checked_tables(romg, (991, 194, 458, 880))
    require([len(t) for t in earlier + [stage]] == [159, 413, 2761, 484], "Wrong tables")
    histories, edges, protected = [], set(), set()
    for read, last in sources:
        calls, _ = requests(read, last)
        histories.append(calls)
        trace = read("gran67.tsv")
        edges.update(crossings(trace))
        protected.update(opening(trace))
    result = choose(earlier, stage, histories, edges, protected)
    added = set(result) - set(stage)
    return result, dict(added=len(added), activations=activations(earlier, result),
                        edges=len(edges), protected=len(protected),
                        coverage=[coverage(c, edges, added) for c in histories])


def source(path, last):
    return (lambda f: (path / f).read_bytes()), last


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("romg", "origin35000", "origin8240", "origin17100"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    _, report = summarize(args.romg.read_bytes(), [source(args.origin35000, 4000),
                          source(args.origin8240, 4000), source(args.origin17100, 4100)])
    print(json.dumps(report, indent=2))
