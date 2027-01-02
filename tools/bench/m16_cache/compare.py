"""Compare two complete M16 cache traces without packaging any capture data."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

STEP = "n field gf upd tick rng1 rng2 count timer pad p1 p3 p2 p4 hfight hall queued dropped".split()
GAME = [STEP.index(k) for k in "gf upd rng1 rng2 count timer pad p1 p3 p2 p4 hfight".split()]
LOAD = 0x06010C20
PUT = 0x0601091C
RECORD = 338 * 4


def require(test, message):
    if not test:
        raise ValueError(message)


def steps(data, last):
    require(last >= 4000, "Unexpected step count")
    return step_records(data, last)


def step_records(data, last):
    lines = data.decode("ascii").splitlines()
    require(lines and lines[0].split() == STEP, "Unexpected step columns")
    rows = [line.split() for line in lines[1:]]
    require(len(rows) == last + 1, "Unexpected step count")
    require(all(len(row) == len(STEP) and int(row[0]) == i for i, row in enumerate(rows)),
            "Incomplete step sequence")
    fields = [int(row[1]) for row in rows]
    require(fields[0] >= 1 and fields == sorted(fields), "Invalid refresh sequence")
    return fields, rows


def picture_changes(data, begin, end, *, edges=None):
    # This recorder wrote its binary stream through Windows text mode.
    raw = data.replace(b"\r\n", b"\n")
    require(raw.replace(b"\n", b"\r\n") == data and len(raw) % 72 == 0,
            "Invalid visible stream")
    rows = list(struct.iter_unpack("<18I", raw))
    require(end <= len(rows) and all(v[0] == i for i, v in enumerate(rows, 1)),
            "Incomplete visible stream")
    previous = rows[begin - 1][1]
    changes = []
    for field, serial, *_ in rows[begin:end]:
        require(0 <= serial - previous <= 2, "Invalid shown serial")
        if serial != previous:
            changes.append(field)
        previous = serial
    require(len(changes) >= 2, "Insufficient picture changes")
    spans = (changes[0] - begin, end - changes[-1])
    if edges is None:
        require(max(spans) < 30, "Long open interval at comparison boundary")
    else:
        edges.extend(spans)
    return changes


def picture_gaps(data, begin, end):
    changes = picture_changes(data, begin, end)
    return [b - a for a, b in zip(changes, changes[1:])]


def requests(data, begin, end):
    require(data and len(data) % (2 * RECORD) == 0, "Incomplete cache calls")
    calls = []
    for i, offset in enumerate(range(0, len(data), 2 * RECORD), 1):
        left = struct.unpack_from(">10I", data, offset)
        right = struct.unpack_from(">10I", data, offset + RECORD)
        require(left[0] == right[0] == i and left[1] <= right[1] and
                left[3] in (LOAD, PUT) and right[3] == 0 and left[4] == right[4],
                "Invalid cache call pair")
        if left[3] == LOAD:
            require(right[8] in (0, 1) and left[6] > 0, "Invalid load result")
            calls.append((left[4:7], bool(right[8]), begin <= left[1] < end))
    require(calls, "No data requests")
    return calls


def program_requests(data, begin, end):
    calls = []
    pending = None
    for line in data.splitlines():
        fields = line.split()
        if len(fields) < 8:
            raise ValueError("Short program cache record")
        if fields[2] != b"load":
            continue
        field, returning, section, hit = (int(fields[i]) for i in (0, 3, 4, 7))
        if returning == 0:
            require(pending is None, "Nested program request")
            pending = (field, section)
        else:
            require(returning == 1 and pending is not None and pending[1] == section
                    and field >= pending[0] and hit in (0, 1), "Invalid program return")
            calls.append((section, bool(hit), begin <= pending[0] < end))
            pending = None
    require(calls and pending is None, "Incomplete program requests")
    return calls


def miss_counts(calls):
    # Include warm-up in the history, but never charge it to the timed window.
    seen, missed = set(), set()
    total = repeat = repeat_miss = 0
    for key, hit, timed in calls:
        if not hit:
            if timed:
                total += 1
                repeat += key in seen
                repeat_miss += key in missed
            missed.add(key)
        seen.add(key)
    return total, repeat, repeat_miss


def changes(before, after, kind):
    require(len(before) == len(after), f"Different {kind} request counts")
    gained = lost = shifted = 0
    first = None
    for index, ((key, hit, timed), (other, new_hit, new_timed)) in enumerate(zip(before, after)):
        require(key == other, f"Different {kind} request at index {index}")
        if timed != new_timed:
            shifted += 1
        elif timed and hit != new_hit:
            gained += new_hit
            lost += hit
            if first is None:
                first = dict(index=index, key=key, trial_hit=new_hit)
    return dict(hits_gained=gained, hits_lost=lost, window_shifts=shifted, first_change=first)


def voices(data, begin, end, starts=None):
    queued = {}
    occurrences = {}
    identifiers = {}
    for line in data.splitlines():
        parts = line.split()
        require(parts and parts[0] in (b"C", b"Q", b"K"), "Invalid sound record")
        if parts[0] == b"C" or not begin <= int(parts[1]) < end:
            continue
        clip, due, born, now = map(int, parts[4:8])
        key = (clip, due, born)
        if parts[0] == b"Q":
            if key not in queued:
                queued[key] = None
                occurrences[clip] = occurrences.get(clip, 0) + 1
                identifiers[key] = (clip, occurrences[clip])
        else:
            require(key in queued and queued[key] is None and now >= due,
                    "Unpaired sound start")
            queued[key] = now - due
            if starts is not None:
                starts.append(identifiers[key])
    require(queued, "No sound requests")
    late = [delay for delay in queued.values() if delay is not None and delay > 1]
    return list(queued), {
        "requests": len(queued),
        "missing": sum(v is None for v in queued.values()),
        "late": len(late),
        "late_sum": sum(late),
    }


def measure(read, last, starts=None, *, report_edges=False):
    # The original A recording stops at 3600. Require explicit selection
    # and a complete trace on both sides, even for this shorter recording.
    require(last == 3600 or last >= 4000, "Unexpected step count")
    fields, rows = step_records(read("step.tsv"), last)
    begin, end = fields[5], fields[min(last, 4000)]
    edges = [] if report_edges else None
    changes = picture_changes(read("visible.bin"), begin, end, edges=edges)
    gaps = [b-a for a, b in zip(changes, changes[1:])]
    long = [gap for gap in gaps if gap >= 30]
    order = requests(read("ranks.bin"), begin, end)
    programs = program_requests(read("keep.tsv"), begin, end)
    misses, repeats, rereads = miss_counts(order)
    program_misses, program_repeats, program_rereads = miss_counts(programs)
    sounds, audio = voices(read("voices.tsv"), begin, end, starts)
    metrics = {
        "elapsed_fields": end - begin,
        "fields_after_step_600": end - fields[600],
        "closed_holds_30": len(long),
        "held_fields_30": sum(long),
        "longest_hold": max(gaps),
        "data_requests_full_trace": len(order),
        "data_misses": misses,
        "data_misses_after_request": repeats,
        "data_misses_after_miss": rereads,
        "program_requests_full_trace": len(programs),
        "program_misses": program_misses,
        "program_misses_after_request": program_repeats,
        "program_misses_after_miss": program_rereads,
        "sound": audio,
    }
    if report_edges:
        metrics.update(picture_changes=len(changes), open_edges=edges,
                       held_fields_30_minimum=sum(long)+sum(e for e in edges if e >= 30),
                       longest_observed_minimum=max(*edges, max(gaps)))
    return rows, order, programs, sounds, metrics


def placement_changes(before, after, rows_a, rows_b, programs_a, programs_b):
    """An execution slot hit bypasses keep_load. No per-call pairing here."""
    def profile(read, rows, programs):
        begin, end = int(rows[5][1]), int(rows[min(4000, len(rows)-1)][1])
        groups = Counter(key for key, _, timed in programs if timed)
        sectors = Counter()
        previous = 0
        sizes = {}
        directory = False
        for line in read("ldchk.tsv").splitlines():
            f = line.split()
            require(len(f) >= 4, "Short loader record")
            if f[3] != b"OVL.BIN":
                continue
            require(len(f) == 9 and f[2] == b"read" and f[7] == b"same",
                    "Unverified program read")
            field, offset, count, length = (int(f[i]) for i in (0, 4, 5, 6))
            require(field >= previous and offset >= 0 and count > 0 and length == count * 2048,
                    "Invalid program read")
            previous = field
            if offset == 0:
                require(count == 2 and not directory, "Invalid program directory")
                directory = True
            else:
                require(directory and offset >= 2, "Missing program directory")
            identity = (count, int(f[8], 16))
            require(sizes.setdefault(offset, identity) == identity, "Changed program bytes")
            if offset and begin <= field < end:
                sectors[offset] += 1
        require(directory and len(sizes) > 1, "Missing program reads")
        return groups, sectors, sizes

    a, x, ids = profile(before, rows_a, programs_a)
    b, y, other = profile(after, rows_b, programs_b)
    require(all(ids[k] == other[k] for k in ids.keys() & other.keys()),
            "Different program payloads")

    def differences(left, right):
        return {k: [left[k], right[k]] for k in sorted(left.keys() | right.keys())
                if left[k] != right[k]}

    return dict(same_request_order=[key for key, _, _ in programs_a] ==
                                   [key for key, _, _ in programs_b],
                lookups_by_group=differences(a, b),
                completed_reads=[sum(x.values()), sum(y.values())],
                reads_by_start_sector=differences(x, y))


def compare(before, after, last=4000, *, placement=False):
    starts_a, starts_b = [], []
    a, loads_a, programs_a, audio_a, baseline = measure(before, last, starts_a)
    b, loads_b, programs_b, audio_b, trial = measure(after, last, starts_b)
    for step, (x, y) in enumerate(zip(a, b)):
        for i in GAME:
            require(x[i] == y[i], f"Different {STEP[i]} at step {step}")
    same_clips = [x[0] for x in audio_a] == [x[0] for x in audio_b]
    played_a, played_b = set(starts_a), set(starts_b)
    return {
        "checked_steps": len(a),
        "data_changes": changes(loads_a, loads_b, "data"),
        "program_changes": (placement_changes(before, after, a, b, programs_a, programs_b)
                            if placement else changes(programs_a, programs_b, "program")),
        "same_clip_order": same_clips,
        "lost_starts": sorted(played_a - played_b) if same_clips else None,
        "restored_starts": sorted(played_b - played_a) if same_clips else None,
        "same_start_order": starts_a == starts_b,
        "different_start_positions": (sum(x != y for x, y in zip(starts_a, starts_b))
                                      if played_a == played_b else None),
        "same_sound_schedule": audio_a == audio_b,
        "whole_ram_hash_differences": sum(x[15] != y[15] for x, y in zip(a, b)),
        "baseline": baseline,
        "trial": trial,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--last", type=int, default=4000, help="Expected final step of both captures")
    parser.add_argument("--placement", action="store_true",
                        help="Compare program slots using loader completions when lookup order may change")
    args = parser.parse_args()
    result = compare(lambda name: (args.baseline / name).read_bytes(),
                     lambda name: (args.trial / name).read_bytes(), args.last, placement=args.placement)
    print(json.dumps(result, indent=2))
