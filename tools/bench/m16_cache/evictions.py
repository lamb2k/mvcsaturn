"""Audit M16 cache removals against the actual destination of each write."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import struct

from clusters import PACKED_PUT, RAW_PUT
from compare import LOAD, RECORD, requests, require, step_records


def entries(raw, offset):
    result = {}
    for i in range(160):
        tag, at = struct.unpack_from(">HH", raw, offset + 40 + i * 8)
        if tag:
            key = (tag & 4095) - 1
            units = 1 + ((tag >> 12) & 7)
            require(0 <= key < 3840 and key not in result and (at & 15) + units <= 16,
                    "Bad tag or crossing page")
            result[key] = (at, at + units)
    return result


def outside(before, after, key):
    """Removed tags beyond the minimum forced by this destination and tag cap."""
    lo, hi = after[key]
    removed = before.keys() - after.keys()
    overlap = {k for k, (a, b) in before.items() if k != key and a < hi and lo < b}
    require(overlap <= removed, "Surviving tag overlaps insertion")
    spare = removed - overlap
    # Full directory with no spatial conflict still needs one free tag.
    need = int(len(before) == 160 and key not in before and not overlap)
    require(len(spare) >= need, "Tag capacity exceeded")
    return removed, spare, len(spare) - need


def ownership(data, page_map):
    """Return program and allocator observations at program cache calls."""
    require(len(page_map) == 2052 and data and len(data) % 2676 == 0,
            "Invalid ownership stream")
    count = struct.unpack_from(">I", page_map)[0]
    require(0 < count <= 704, "Bad pool size")
    samples = []
    for base in range(0, len(data), 2676):
        field = struct.unpack_from(">I", data, base)[0]
        require(not samples or samples[-1][0] <= field, "Out-of-order sample")
        reserved = set()
        for i in range(base + 1328, base + 1968, 20):
            group, *runs = struct.unpack_from(">H10x3H", data, i)
            if group:
                for run in runs:
                    length, page = run & 15, run >> 4
                    if length:
                        require(page + length <= count, "Invalid program page")
                        reserved.update(range(page, page + length))
        top = struct.unpack_from(">I", data, base + 2672)[0]
        owners = data[base + 1968:base + 1968 + count]
        samples.append((field, reserved, owners, top))
    return samples


def claims(samples, lo, first, last):
    """Track owners independently of cache tag survival or later writes."""
    seen = programs_seen = claimed = 0
    for field, programs, owners, top in samples:
        if field < first:
            continue
        if field > last:
            break
        seen += 1
        if lo >= 0x3000:
            if (lo - 0x3000) * 256 < top:
                claimed += 1
        else:
            page = lo // 16
            require(page < len(owners), "Invalid pool address")
            programs_seen += page in programs
            claimed += bool(owners[page])
    return dict(samples=seen, program_samples=programs_seen, owner_samples=claimed)


def unclaimed(samples, lo, first, last):
    report = claims(samples, lo, first, last)
    return bool(report["samples"] and not report["program_samples"] and not report["owner_samples"])


def audit(raw, start, end, samples=()):
    requests(raw, start, end)
    rows = defaultdict(list)
    pending = {}
    installed = {}
    primary = None
    for off in range(0, len(raw), RECORD * 2):
        _, field, step, op, arg, x, size, _, _, caller = struct.unpack_from(">10I", raw, off)
        if op == LOAD:
            require(0 <= arg < 3840 and x < 2048 and arg * 2048 + x + size <= 3840 * 2048,
                    "Invalid request")
            hit = struct.unpack_from(">I", raw, off + RECORD + 32)[0]
            primary = None if hit else arg
            if start <= field < end:
                for key in range(arg, arg + 1 + (x + size - 1) // 2048):
                    if key in pending:
                        require(not hit, "Removed tag unexpectedly hit")
                        row, span = pending.pop(key)
                        row["asked_again"] += 1
                        row["requests"].add(off)
                        old = row["displaced"][key]
                        row["later_requests"].append(dict(
                            sector=key, step=step-1, field=field, previous=old,
                            **claims(samples, old[0], row["field"], field)))
                        if span is not None and x + size <= 2048:
                            row["intact"].add(off)
                            if key in installed and unclaimed(samples, span[0], installed[key], field):
                                row["screened"].add(off)
            continue
        require(caller in (PACKED_PUT, RAW_PUT), "Unknown insertion source")
        key = (arg & 4095) - 1
        require(0 <= key < 3840, "Invalid inserted sector")
        if caller == RAW_PUT:
            role = "raw"
            primary = None
        else:
            require(primary is not None, "No preceding cache miss")
            role = "demand" if key == primary else "neighbour"
            if role == "demand":
                primary = None
        old = struct.unpack_from(">8I", raw, off + 1320)
        new = struct.unpack_from(">8I", raw, off + RECORD + 1320)
        wrote = (new[1] - old[1]) & 0xffffffff
        require(wrote in (0, 1), "Bad write counter")
        if not wrote:
            continue
        installed[key] = field
        if not start <= field < end:
            continue
        before = entries(raw, off)
        after = entries(raw, off + RECORD)
        require(key in after and not (after.keys() - before.keys() - {key}),
                "Unexpected written key")
        units = 1 + ((arg >> 12) & 7)
        require(after[key][1] - after[key][0] == units, "Size mismatch")
        removed, spare, extra = outside(before, after, key)
        row = dict(role=role, units=units, field=field, step=step - 1, sector=key,
                   tags=len(before), new_tag=key not in before,
                   removed=len(removed), outside=len(spare),
                   extra=extra, asked_again=0, requests=set(), intact=set(), screened=set(),
                   later_requests=[], destination=after[key], displaced={k: before[k] for k in spare},
                   owned_checks=(new[6] - old[6]) & 0xffffffff)
        rows[role].append(row)
        pending.pop(key, None)
        lo, hi = after[key]
        # Test each removed tag independently against later recorded writes.
        # A full directory requires another eviction even if the bytes survive.
        for k, (owner, span) in pending.items():
            if span and (len(after) == 160 or (span[0] < hi and lo < span[1])):
                pending[k] = owner, None
        for k in spare:
            pending[k] = row, before[k] if len(after) < 160 else None
    return rows


def directory_pressure(rows):
    """Separate tag exhaustion from the cost of making contiguous space."""
    full = [r for r in rows if r["tags"] == 160 and r["new_tag"]]
    overlap = [r for r in full if r["removed"] > r["outside"]]
    return dict(peak_before=max((r["tags"] for r in rows), default=0),
                full_new=len(full), full_no_overlap=len(full) - len(overlap),
                full_overlap=len(overlap),
                full_overlap_with_extra=sum(r["outside"] > 0 for r in overlap),
                full_overlap_later_misses=len(set().union(*(r["requests"] for r in overlap))))


def stats(rows):
    pressured = [r for r in rows if r["removed"]]
    peak = max(pressured, key=lambda r: r["removed"], default=None)
    keys = ("step", "field", "sector", "role", "removed", "outside", "owned_checks",
            "tags", "destination", "later_requests")
    return dict(
        writes=len(rows), with_removals=len(pressured), directory=directory_pressure(rows),
        median_if_removing=median(r["removed"] for r in pressured) if pressured else None,
        worst=max((r["removed"] for r in rows), default=0),
        **{k: sum(r[k] for r in rows)
           for k in ("removed", "outside", "extra", "owned_checks", "asked_again")},
        distinct_later_misses=len(set().union(*(r["requests"] for r in rows))),
        no_recorded_conflict=len(set().union(*(r["intact"] for r in rows))),
        clear_samples=len(set().union(*(r["screened"] for r in rows))),
        worst_example={k: peak[k] for k in keys} if peak else None)


def nonfull(rows):
    """Removals outside a write when at least one directory slot was free."""
    selected = [r for r in rows if r["tags"] < 160 and r["outside"]]
    return dict(combined=stats(selected),
                by_source={role: stats([r for r in selected if r["role"] == role])
                           for role in ("demand", "neighbour", "raw")})


def raw_tails(raw, start, end):
    """Measure tagged space at cache call boundaries, including warm-up survivors."""
    active = set()
    keys = set()
    writes = short = peak = peak_short = peak_tags = full = victims = calls = hits = 0

    def sample(tags):
        nonlocal peak_tags, peak, peak_short
        peak_tags = max(peak_tags, len(tags))
        peak = max(peak, len(active))
        peak_short = max(peak_short, sum(tags[k][1] - tags[k][0] == 1 for k in active))

    for off in range(0, len(raw), RECORD * 2):
        _, field, _, op, arg, x, size, _, _, caller = struct.unpack_from(">10I", raw, off)
        if field >= end:
            break
        timed = field >= start
        before = entries(raw, off)
        after = entries(raw, off + RECORD)
        active.intersection_update(before)
        if timed:
            sample(before)
            if op == LOAD and any(arg <= k <= arg + (x + size - 1) // 2048 for k in active):
                calls += 1
                hits += struct.unpack_from(">I", raw, off + RECORD + 32)[0]
        active.intersection_update(after)
        if op != LOAD:
            old = struct.unpack_from(">I", raw, off + 1324)[0]
            new = struct.unpack_from(">I", raw, off + RECORD + 1324)[0]
            key = (arg & 4095) - 1
            if old != new:
                active.discard(key)
                if caller == RAW_PUT and x == 0x202EF4F8 and key % 3 == 2:
                    require(arg >> 12 in (8, 15) and key in after, "Invalid raw tail")
                    active.add(key)
                    if timed:
                        writes += 1
                        short += int(arg >> 12 == 8)
                        keys.add(key)
                        victims += len(before.keys() - after.keys())
                        full += int(len(before) == 160)
        if timed:
            sample(after)
    return dict(writes=writes, short_writes=short, distinct=len(keys), removed=victims,
                full_at_write=full, peak_tags=peak_tags, peak_tails=peak,
                peak_bytes_omitted=peak_short * 1792, requests=calls, hits=hits)


def report(read, last=4000):
    data = read("step.tsv")
    require(last in (3600, 4000, 4100), "Unknown recording length")
    fields, _ = step_records(data, last)
    samples = ownership(read("rk.bin"), read("rkpg.bin"))
    raw = read("ranks.bin")
    rows = audit(raw, fields[5], fields[min(last, 4000)], samples)
    all_rows = [r for group in rows.values() for r in group]
    candidates = []
    for row in all_rows:
        for off in sorted(row["screened"]):
            _, field, step, _, key = struct.unpack_from(">5I", raw, off)
            candidates.append(dict(writer=row["sector"], source=row["role"],
                                   write_step=row["step"], write_field=row["field"],
                                   requested=key, miss_step=step - 1, miss_field=field))
    return dict(by_source={k: stats(v) for k, v in rows.items()},
                raw_tails=raw_tails(raw, fields[5], fields[min(last, 4000)]),
                two_kib=stats([r for r in all_rows if r["units"] == 8]),
                all_writes=stats(all_rows),
                nonfull_outside=nonfull(all_rows),
                candidates=sorted(candidates, key=lambda r: r["miss_field"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda n: (args.directory / n).read_bytes(), args.last), indent=2))
