"""Host-only placement check for the stage 3 matchup with fighter table 38."""
import argparse
import json
from pathlib import Path

from compare import require
from granule_plan import runs
from granule_profile import checked_tables
from granule_slots import activations, source, summarize
from granule_spans import crossings, groups


def before_stage(data):
    """Keep both ends of every observed early access, including calls before entry 38."""
    protected = set()
    sequence = []
    for line in data.splitlines():
        row = line.split()
        require(len(row) >= 3, "Short probe record")
        if row[2] == b"enter":
            sequence.append(tuple(map(int, row[3:5])))
            if sequence[-1] == (51, 384):
                break
        elif row[2] == b"key":
            require(len(row) == 6, "Malformed key record")
            addr, size = map(int, row[3:5])
            require(0 <= addr < addr + size <= 4194304, "Invalid early access")
            protected.update(range(addr // 64, (addr + size - 1) // 64 + 1))
    expected = [(entry, offset) for entry, n in [(63, 159), (18, 413), (38, 2761), (51, 484)]
                for offset in range(0, n, 384)]
    require(sequence == expected and protected, "Missing or unexpected preload sequence")
    return protected


def place(earlier, fighter, stage, extra, protected, edges):
    """Only reuse an earlier slot if the stage will supply its original key."""
    active = activations(earlier, fighter)
    first = {page: i for i, page in active}
    for table in earlier:
        first.update(dict.fromkeys((k // 64 for k in table), -1))
    keep = {fighter[i] for i, _ in active} | protected
    movable = set(stage).intersection(fighter) - keep
    blocked = set().union(*earlier) | set(fighter) | set(stage) | protected
    require(extra and extra.isdisjoint(blocked), "Conflicting additions")
    links = groups(edges)
    chains = {links.get(k, (k,)) for k in extra}
    require(all(extra.issuperset(c) for c in chains), "Partial chain")
    free = list(runs([i for i, k in enumerate(fighter) if k in movable]))
    result = fighter.copy()
    accepted = set()

    def limit(chain):
        return max(first.get(k // 64, len(fighter)) - j for j, k in enumerate(chain))

    for chain in sorted(chains, key=lambda c: (-limit(c), -len(c), c)):
        # Pack from the end. Every page must be open before its first addition.
        options = [(-h[-1], len(h), i) for i, h in enumerate(free)
                   if len(h) >= len(chain) and h[-len(chain)] > limit(chain)]
        if not options:
            continue
        accepted.update(chain)
        _, _, i = min(options)
        h = free[i]
        result[h[-len(chain)]:h[-1]+1] = chain
        free[i] = h[:-len(chain)]
    require(len(result) == len(set(result)) == len(fighter)
            and accepted and set(result) - set(fighter) == accepted
            and activations(earlier, result) == active, "Changed page allocation or key count")
    require(all(x == y or (x in movable and y in extra)
                for x, y in zip(fighter, result)), "Displaced a persistent key")
    return result, len(movable)


def plan(romg, sources):
    *early, fighter, stage = checked_tables(romg, (991, 194, 458, 880))
    slots, _ = summarize(romg, sources)
    protected, edges = set(), set()
    for read, _ in sources:
        data = read("gran67.tsv")
        protected.update(before_stage(data))
        edges.update(crossings(data))
    result, room = place(early, fighter, stage, set(slots) - set(stage), protected, edges)
    return result, dict(candidate_slots=room, protected=len(protected),
                        changed=len(set(result) - set(fighter)))


def check_early(raw, retired, added, start, mapped):
    """Verify all logged address ranges before the stage's final registration pass."""
    count = 0
    last = start
    for line in raw.splitlines():
        field, step, address, length = map(int, line.split())
        require(last <= field <= mapped and step == 1 and
                0 <= address < address + length <= 4194304, "Invalid early read")
        keys = range(address // 64, (address + length - 1) // 64 + 1)
        require(retired.isdisjoint(keys) and added.isdisjoint(keys), "Early access changed")
        count += 1
        last = field
    require(count, "No early observations")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("romg", "origin35000", "origin8240", "origin17100"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    _, report = plan(args.romg.read_bytes(), [source(args.origin35000, 4000),
                     source(args.origin8240, 4000), source(args.origin17100, 4100)])
    print(json.dumps(report, indent=2))
