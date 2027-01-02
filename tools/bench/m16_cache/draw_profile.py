"""Measure M16 picture timing and count drawing instructions in a Ymir capture."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

from compare import require, steps

BEGIN = 0x06023EDC
END = 0x060260A0
GROUPS = (END - BEGIN + 255) // 256
BUCKET = 128
DETAIL = struct.Struct(f"<{(END - BEGIN) // 2}I")
COARSE = struct.Struct(f"<{GROUPS + 1}I")


def text_rows(data):
    # Windows text-mode output from picture.bin and scope.bin.
    raw = data.replace(b"\r\n", b"\n")
    require(raw.replace(b"\n", b"\r\n") == data and len(raw) % 128 == 0,
            "Invalid recorder stream")
    result = list(struct.iter_unpack("<32I", raw))
    require(result and all(q[0] == i for i, q in enumerate(result, 1)),
            "Invalid field numbers")
    return result


def picture_times(pictures, begin, end):
    require(1 <= begin < end <= len(pictures), "Missing pictures")
    window = pictures[begin - 1:end]
    # At most one job is in flight. Infer the serial offset at boundaries
    # with no pending job, then verify it over the entire window.
    offsets = {q[7] - q[2] for q in window if q[1] == q[2]}
    require(len(offsets) == 1, "Unstable or unknown handoff numbering")
    bias = offsets.pop()
    marks = {1: {}, 2: {}, 7: {}, 8: {}}
    skipped = set()
    for i, q in enumerate(window):
        hand, done, start, shown = q[1] + bias, q[2] + bias, q[7], q[8]
        require(done <= start <= hand <= done + 1 and shown <= start <= shown + 1,
                "Queue bounds exceeded")
        if not i:
            continue
        for column, serial in zip(marks, (hand, done, start, shown)):
            delta = q[column] - window[i - 1][column]
            require(delta in (0, 1) or (column == 8 and delta == 2),
                    "Unexpected serial jump")
            if delta:
                marks[column][serial] = q[0]
            if delta == 2:
                # Neither display timestamp in this jump can be isolated.
                skipped.update((serial - 1, serial))
    handed, completed, started, displayed = marks.values()
    complete = set.intersection(*(set(m) for m in marks.values())) - skipped
    require(complete, "No fully observed jobs")
    times = Counter()
    for serial in complete:
        f, g = handed[serial], started[serial]
        h, j = completed[serial], displayed[serial]
        require(f <= g <= h and g <= j, "Invalid picture event order")
        times["handoff_to_start"] += g - f
        times["start_to_display"] += j - g
        times["start_to_completion"] += h - g
    return dict(complete_jobs=len(complete), ambiguous_displays=len(skipped), **times)


def draw_counts(data, scope, begin, end):
    require(1 <= begin < end <= len(scope), "Incomplete scope")
    totals, batch = [0] * GROUPS, [0] * GROUPS
    detail = [0] * (DETAIL.size // 4)
    offset = batches = 0
    for expected, row in enumerate(scope, 1):
        require(offset + COARSE.size <= len(data), "Missing draw field")
        f, *counts = COARSE.unpack_from(data, offset)
        offset += COARSE.size
        require(f == expected == row[0] and sum(counts) == row[6],
                f"Draw count mismatch at refresh {expected}")
        for i, n in enumerate(counts):
            batch[i] += n
            if begin < f <= end:
                totals[i] += n
        if f % BUCKET:
            continue
        require(offset + DETAIL.size <= len(data), "Missing instruction counts")
        values = DETAIL.unpack_from(data, offset)
        offset += DETAIL.size
        require(batch == [sum(values[i:i+128]) for i in range(0, len(values), 128)],
                f"Instruction count mismatch through refresh {f}")
        batch = [0] * GROUPS
        if f - BUCKET >= begin and f <= end:
            batches += 1
            for i, n in enumerate(values):
                detail[i] += n
    require(offset == len(data), "Trailing draw data")
    require(batches > 0, "No full instruction intervals")
    return totals, detail, batches


def report(read, last=4000):
    fields, _ = steps(read("step.tsv"), last)
    pictures = text_rows(read("picture.bin"))
    scope = text_rows(read("scope.bin"))
    require(len(pictures) == len(scope), "Recording lengths differ")
    begin, end = fields[5], fields[4000]
    totals, detail, batches = draw_counts(read("draw31.bin"), scope, begin, end)
    ranked = sorted(range(GROUPS), key=lambda i: -totals[i])
    return dict(
        elapsed_refreshes=end - begin,
        timing=picture_times(pictures, begin, end),
        draw_callbacks=sum(totals),
        top_groups=[(hex(BEGIN + i * 256), totals[i]) for i in ranked[:8]],
        detailed_refreshes=batches * BUCKET,
        detailed_callbacks=sum(detail),
        most_executed=[(hex(BEGIN + 2 * i), detail[i])
                       for i in sorted(range(len(detail)), key=lambda i: -detail[i])[:12]],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda name: (args.capture / name).read_bytes(), args.last), indent=2))
