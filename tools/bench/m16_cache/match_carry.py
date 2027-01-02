"""Test whether a repeated M16 graphics pack fits between the observed allocations."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import sys

from compare import require, step_records
from evictions import ownership
from fighter_pool import encoded_ranges, sizes
from preload_replay import POOL, residency
from preload_tiles import tiles


def deliveries(raw):
    loads = []
    for line in raw.splitlines():
        a = line.split()
        if a[3] != b"MX09.BIN":
            continue
        require(len(a) == 9 and a[1:3] == [b"S", b"read"] and a[7] == b"same",
                "Unverified MX09 transfer")
        f, start, n, length = map(int, (a[0], *a[4:7]))
        require(length == 2048*n and n == min(10, 166-start) and n > 0 and
                start == len(loads)%17*10 and (not loads or f >= loads[-1][0]),
                "Unexpected MX09 range")
        loads.append((f, start, n, int(a[8], 16)))
    require(len(loads) == 34 and [x[1:] for x in loads[:17]] == [x[1:] for x in loads[17:]],
            "Need two complete matching copies of MX09")
    return loads[16][0], loads[17][0], loads[-1][0]


def classify(misses, spans, chunks):
    """A returned chunk may still need copying before the tile can be used."""
    counts = Counter()
    present = set()
    for field, key in misses:
        if key not in spans:
            counts["outside_pack"] += 1
            continue
        present.add(key)
        end = spans[key][1]
        done = next((f for f, limit in chunks if end <= limit), None)
        require(done is not None, "Missing last byte")
        counts["earlier" if done < field else "same" if done == field else "later"] += 1
    return dict(delivery=counts, distinct=len(present),
                bytes_by_key=sum(spans[k][1]-spans[k][0] for k in present))


def timing(read, packed, *, missed=None):
    from partner_preload import loader_sum
    raw = read("ldchk.tsv")
    _, second, complete = deliveries(raw)
    fields, _ = step_records(read("step.tsv"), 4000)
    require(len(packed) == 166*2048 and second < fields[5] < complete < fields[160],
            "Wrong file or opening")
    chunks = []
    for row in [r for r in map(bytes.split, raw.splitlines()) if r[3] == b"MX09.BIN"][-17:]:
        start = int(row[4])*2048
        end = start+int(row[6])
        # The recorder omits leading zeroes in its hexadecimal output.
        require(int(loader_sum(packed[start:end]), 16) == int(row[8], 16), "Different MX09 content")
        chunks.append((int(row[0]), end))
    misses = []
    summary, _, counts, _ = tiles(read, fields[5], fields[160], fields[4000], miss_fields=misses)
    if missed is not None:
        missed.update(counts)
    return dict(**summary, **classify(misses, encoded_ranges(packed), chunks))


def coverage(counts, packs):
    """Count alternative sources separately. Each key can belong to several packs."""
    sources = {}
    unlisted = set(counts)
    for name, ranges in packs.items():
        keys = counts.keys() & ranges.keys()
        unlisted.difference_update(keys)
        sources[name] = dict(keys=len(keys), events=sum(counts[k] for k in keys),
                             encoded_bytes=sum(ranges[k][1]-ranges[k][0] for k in keys))
    return dict(keys=len(counts), events=sum(counts.values()), sources=sources, unlisted=len(unlisted))


def carry_window(samples, first, second, complete):
    """Use the original layout. Do not treat a free owner byte as a write guarantee."""
    # Two extents leave the whole 18-page reader reservation untouched.
    staging = set(range(574, 620)) | set(range(638, 675))
    tail = set(range(574, 609))
    reserved = set(range(620, 638))
    def held(row):
        _, programs, owners, _ = row
        return programs | {i for i, value in enumerate(owners) if value}

    def pack(row):
        return {j for j, owner in enumerate(row[2]) if owner == 2}

    early = next((r for r in samples if first <= r[0] < second and len(pack(r)) == 83), None)
    late = next((r for r in samples if r[0] >= complete and len(pack(r)) == 83), None)
    require(early and late, "Missing pack snapshots")
    target = pack(late)
    require(target & staging == tail and not target & reserved and set(range(8)) <= target,
            "Different destination pages")
    moves = target - tail
    candidates = [r for r in samples if early[0] < r[0] < second and not held(r) & target]
    require(candidates, "No observed handoff")
    handoff = candidates[-1][0]
    history = [r for r in samples if first <= r[0] <= handoff]
    free = set(range(691)).difference(*(held(r) for r in history))
    require(staging <= free, "Staging conflict")
    # The original second load gradually fills the destination. Check that no
    # unrelated claimant was observed there before the last page arrived.
    for row in samples:
        if handoff <= row[0] <= late[0]:
            require(not (held(row)-pack(row)) & target and not row[1] & target,
                    "Late ownership conflict")
    return dict(first_83=early[0], handoff=handoff, second_83=late[0],
                observations=len(history), always_free=len(free), common=len(pack(early) & target),
                pages_to_move=len(moves), candidate_copy_bytes=len(moves)*4096,
                temporary_overlap=len(staging & reserved))


def inspect(read, packed):
    require(len(packed) == 166*2048, "Unexpected MX09 length")
    lengths = sizes(packed)
    head = (struct.unpack_from(">I", packed, 36)[0]+4095)//4096
    require(head == 8, "Different contiguous header")
    first, second, complete = deliveries(read("ldchk.tsv"))
    fields, _ = step_records(read("step.tsv"), 4000)
    require(first < second < fields[0] <= fields[5] < complete < fields[160],
            "Different MX09 timing")
    mapping = read("rkpg.bin")
    require(struct.unpack_from(">I691H", mapping) == (691, *POOL), "Unexpected page mapping")
    changes = [(f, *ownership(row, mapping)[0][1:]) for f, row in
               residency(read("residency25.bin"), first, fields[160]) if first <= f <= fields[160]]
    other = [r for r in ownership(read("rk.bin"), mapping) if first <= r[0] <= fields[160]]
    result = carry_window(sorted(changes+other, key=lambda r: r[0]), first, second, complete)
    _, _, misses, _ = tiles(read, fields[5], fields[160], fields[4000])
    result.update(first_end=first, second_start=second, second_end=complete, head_pages=head,
                  missed=sum(misses.values()), in_pack=sum(n for k, n in misses.items() if lengths.get(k, 0)>1))
    return result, Counter({k: n for k, n in misses.items() if lengths.get(k, 0)>1})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--delivery-only", action="store_true", help="compare read completions with missed fetches")
    parser.add_argument("--also", type=Path, nargs="+", help="other MVT6 packs to check for the same keys")
    args = parser.parse_args()
    if args.also and not args.delivery_only:
        parser.error("--also requires --delivery-only")
    packed = args.pack.read_bytes()
    if args.delivery_only:
        files = [args.pack, *(args.also or [])]
        packs = {p.name: encoded_ranges(p.read_bytes()) for p in files}
        require(len(packs) == len(files), "Duplicate pack name")
        before, after = Counter(), Counter()
        control, trial = [timing(lambda name: (p/name).read_bytes(), packed, missed=counts)
                          for p, counts in [(args.control, before), (args.trial, after)]]
        print(json.dumps(dict(control=control, trial=trial, extra=coverage(after-before, packs),
                              fewer=coverage(before-after, packs)), indent=2))
        sys.exit(0)
    (control, a), (trial, b) = [inspect(lambda name: (p/name).read_bytes(), packed)
                                for p in (args.control, args.trial)]
    print(json.dumps(dict(control=control, trial=trial, extra_in_pack=sum((b-a).values()),
                          fewer_in_pack=sum((a-b).values())), indent=2))
