"""Compare a private, instrumented sparse-reader trial with a matched Trial 4 control."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import GAME, measure, picture_changes, require, step_records
from effect_delays import changes as effect_changes, effects
from park_check import music
from preload_tiles import compare_tiles

LONG = 0x0601716c
FILL = 0x06017370
PIECE = 0x060170fc


def eligible(size, irq, op):
    """First instruction after the call loads the requested width from R0."""
    return not irq and (size, op & 0xf0ff) in ((1, 0x6000), (2, 0x6001))


def consumers(raw, last):
    require(raw and len(raw) % 48 == 0, "Short caller trace")
    counts = Counter()
    previous = 0
    for field, step, pc, sp, irq, address, size, ret, first, *_ in struct.iter_unpack("<12I", raw):
        require(field >= previous and 1 <= step <= last+1 and pc in (LONG, FILL, PIECE)
                and irq in (0, 1) and sp % 4 == 0 and ret % 2 == 0, "Invalid caller")
        previous = field
        if step < 161 or step > 4000:
            continue
        name = {LONG: "long", FILL: "fill", PIECE: "piece"}[pc]
        counts[name] += 1
        if pc != PIECE and eligible(size, irq, first >> 16):
            counts[name+"_direct"] += 1
    return dict(counts)


def returns(data, last, *, helpers=False, split=None):
    lines = data.splitlines()
    require(len(lines) > 1, "No reader results")
    init = lines[0].split()
    require(len(init) == 4 and init[2] == b"init", "Missing installation")
    field, step = map(int, init[:2])
    require(161 <= step <= 4000, "Unexpected activation")
    stats = Counter()
    keys = set()
    separate = iter(split.splitlines()) if split is not None else None
    split_stats = Counter()
    for line in lines[1:]:
        row = line.split()
        require(len(row) == 8 and row[2] in (b"hit", b"miss"), "Bad reader record")
        f, s, irq, addr, size, ret, sp = map(int, row[:2]+row[3:])
        require(f >= field and step <= s <= last+1 and irq == 0
                and (size in (1, 2) or (helpers and size == 4 and
                     (addr%64 <= 60 or (separate is not None and addr%64 == 62))))
                and 0 <= addr <= 4194304-size and ret % 2 == 0 and sp % 4 == 0,
                "Invalid short return")
        field, step = f, s
        if separate is not None and addr%64+size > 64:
            log = next(separate, b"").split()
            require(len(log) == 3, "Missing split lookup")
            when, update, ptr = map(int, log)
            expected = 0x273f090 + addr%4 if row[2] == b"hit" else 0
            require(update == s and when <= f and ptr == expected, "Incorrect split result")
            if step <= 4000:
                split_stats[row[2].decode()] += 1
        if step <= 4000:
            stats[row[2].decode()] += 1
            if row[2] == b"hit":
                keys.add(addr//64)
    require(stats["hit"], "No sparse hits")
    if separate is not None:
        require(split_stats and next(separate, None) is None, "Unmatched split trace")
        stats["split"] = dict(split_stats)
    return dict(first_step=int(init[1])-1, hit_keys=len(keys), **stats)


def counters(raw, start, end):
    """Check the live counters. This workload never opens the parked report."""
    stream = raw.replace(b"\r\n", b"\n")
    require(len(stream) % 72 == 0 and stream.replace(b"\n", b"\r\n") == raw,
            "Damaged meter log")
    rows = list(struct.iter_unpack("<18I", stream))[start-1:end]
    require(len(rows) == end-start+1 and rows, "Short meter log")
    a, b = rows[0], rows[-1]
    for i, row in enumerate(rows):
        require(row[0] == start+i and row[10] == a[10] and (row[10] & 65535) == 257
                and not any(row[12:15]) and row[15:] == a[15:], "Meter state changed")
        if i:
            require(all(row[j] >= rows[i-1][j] for j in range(1, 9)), "Meter reset")
    require(b[3] > a[3] and b[1] > a[1], "Inactive meter")
    return dict(samples=b[3]-a[3], hitch_increments=b[7]-a[7], worst=b[6])


def front_stats(data, calls, last, *, borrow=False):
    """Count full reader calls after the eight-line lookup."""
    if borrow:
        from dual_partner import STOP, PAGE
    fills = misses = previous = 0
    for line in data.splitlines():
        field, step, result = map(int, line.split())
        valid = (result in range(STOP-PAGE, STOP-PAGE+3072, 64) if borrow else result == 0x273f090)
        require(field >= previous and 161 <= step <= last+1 and (not result or valid),
                "Invalid full-reader result")
        previous = field
        if step <= 4000:
            fills += result != 0
            misses += result == 0
    split = calls.get("split", {})
    whole = calls["hit"] - split.get("hit", 0)
    require(0 < fills <= whole and misses + split.get("miss", 0) <= calls.get("miss", 0),
            "Unmatched full-reader calls")
    return dict(fills=fills, misses=misses, direct=whole-fills)


def cadence(changes, begin):
    """Closed intervals only. Ignore a gap straddling the opening boundary."""
    thresholds = (1, 3, 4, 6, 10, 30)
    counts = [0]*len(thresholds)
    for left, right in zip(changes, changes[1:]):
        require(right > left, "Unordered picture changes")
        if left >= begin:
            counts[sum(right-left >= t for t in thresholds)-1] += 1
    return dict(zip(("1-2", "3", "4-5", "6-9", "10-29", "30+"), counts))


def underruns(data, begin, end):
    lines = data.splitlines()
    col = lines[0].split().index(b"s6")
    values = [(int(row[0]), int(row[col])) for line in lines[1:]
              if begin <= int((row := line.split())[0]) <= end]
    require(len(values) == end-begin+1 and values and
            all(field == begin+i and n >= 0 and (not i or n >= values[i-1][1])
                for i, (field, n) in enumerate(values)), "Invalid music counter")
    return values[-1][1]-values[0][1]


def music_start(data, begin, key):
    """Trial 4 stage 3. Return loader completion fields, not drive service times."""
    batches = []
    between = Counter()
    previous = 0
    for line in data.splitlines():
        t = line.split()
        require(len(t) == 9 and t[7] == b"same", "Unverified loader data")
        f = int(t[0])
        require(f >= previous, "Unordered reads")
        previous = f
        if not begin <= f <= key:
            continue
        if t[3].startswith(b"MUS"):
            require(t[3] == b"MUS2D.BIN", "Unexpected first track")
            batches.append((f, int(t[4]), int(t[5])))
        elif len(batches) == 2:
            between[t[3].decode("ascii")[:3]] += 1
    require([(offset, n) for _, offset, n in batches] == [(0, 1), (1, 10), (11, 2)],
            "Unexpected music lead-in")
    header, first, second = (f for f, _, _ in batches)
    return dict(header=header-begin, first=first-begin, second=second-begin,
                between=dict(between), gap=second-first, until_start=key-second)


def report(before, after, last, *, front=False, helpers=False, split=False):
    require(last in (4000, 4100), "Unexpected length")
    require(not split or (front and helpers), "Split trial needs front and helpers")
    require(before("ram0.bin") == after("ram0.bin"), "Different opening RAM")
    a, b = before("ram.bin"), after("ram.bin")
    require(len(a) == len(b) == (last//100+1)*65536, "Wrong RAM sample count")
    for i in range(0x3000, len(a), 65536):
        require(a[i:i+4096] == b[i:i+4096], "Different fighter RAM")
    def run(read):
        fields, rows = step_records(read("step.tsv"), last)
        _, _, programs, _, result = measure(read, last)
        result["consumers"] = consumers(read("consumer84.bin"), last)
        result["after_1500"] = fields[4000]-fields[1500]
        result["first_music"] = music(read, fields[0])-fields[0]
        result["music_underruns"] = underruns(read("snd.tsv"), fields[0], fields[4000])
        result["music_lead"] = music_start(read("ldchk.tsv"), fields[0], fields[0]+result["first_music"])
        changes = picture_changes(read("visible.bin"), fields[5], fields[4000])
        result["changes"] = len(changes)
        result["changes_after_1500"] = sum(f > fields[1500] for f in changes)
        result["cadence"] = cadence(changes, fields[5])
        result["cadence_after_1500"] = cadence(changes, fields[1500]+1)
        result["meter"] = counters(read("visible.bin"), fields[5], fields[4000])
        sounds = effects(read, last)
        late = [e for e in sounds if e["delay"] is not None and e["delay"] > 1]
        result["late_ready_at_first_check"] = sum(e["ready"] for e in late)
        result["late_before_first_check"] = sum(e["first_check"] for e in late)
        result["missing_effects"] = [(e["clip"], e["occurrence"]) for e in sounds
                                     if e["delay"] is None]
        return rows, programs, sounds, result
    rows_a, programs_a, sounds_a, control = run(before)
    rows_b, programs_b, sounds_b, trial = run(after)
    effect_changes(sounds_a, sounds_b)  # Reject a changed request sequence.
    require(all(a[i] == b[i] for a, b in zip(rows_a, rows_b, strict=True) for i in GAME),
            "Fight diverged")
    require([p[0] for p in programs_a] == [p[0] for p in programs_b], "Program requests changed")
    calls = returns(after("sparse85.tsv"), last, helpers=helpers,
                    split=after("split88.tsv") if split else None)
    require(rows_a[:calls["first_step"]] == rows_b[:calls["first_step"]], "Changed opening")
    if front:
        calls["front"] = front_stats(after("full86.tsv"), calls, last)
    return dict(control=control, trial=trial, reader=calls,
                tiles=compare_tiles(before, after, last))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--front", action="store_true")
    parser.add_argument("--helpers", action="store_true")
    parser.add_argument("--split", action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.baseline/f).read_bytes(),
                            lambda f: (args.trial/f).read_bytes(), args.last,
                            front=args.front, helpers=args.helpers, split=args.split), indent=2))
