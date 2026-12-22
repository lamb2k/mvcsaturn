"""Compare MVC836 NTSC scan samples with displayed banks and frames.

Each sample is the first observed master instruction on its line. A stable
sampled interval cannot exclude writes between samples. Pair this check with
the per-store trace. The field callback occurs on line 232, so the visible
lines logged under f feed timed.tsv row f+1.
"""
import argparse
import json
from pathlib import Path
import struct

from field_gaps import active_rows

LINES = (261, 262, 0, 1, 101, 103, 223, 224)
# field, line, blank, mask, pc, request, bank, started, shown, newest,
# applied, framebuffer hash low/high, CRAM as host-order bus longs
SAMPLE = struct.Struct("<13I4096s")


def changed(before, after):
    # Count changed 16-bit colors. The order within a bus long is irrelevant.
    return sum(a != b for a, b in zip(memoryview(before).cast("H"),
                                      memoryview(after).cast("H")))


def isolate_changes(previous, control, first, second, both, width=352):
    """Check two independent interventions against the preceding RGBA picture.

    Each intervention must restore its own pixels exactly. Require disjoint
    effects, no new changes and complete restoration when applied together.
    This checks one picture only. Verify timing and adjacent fields separately.
    """
    size = len(previous)
    arms = (control, first, second, both)
    if width <= 0 or not size or size % (4 * width) or any(len(a) != size for a in arms):
        raise ValueError("incomplete picture")
    if previous != both:
        raise ValueError("combined intervention did not restore picture")
    rows = [{}, {}]
    values = (memoryview(a).cast("I") for a in (previous, control, first, second))
    for index, (old, actual, a, b) in enumerate(zip(*values)):
        if old == actual == a == b:
            continue
        if old == actual or (a, b) not in ((old, actual), (actual, old)):
            raise ValueError(f"changes interact or introduce new pixels at {index}")
        group = rows[0 if a == old else 1]
        line = index // width
        group[line] = group.get(line, 0) + 1
    if not all(rows):
        raise ValueError("inactive intervention")
    return rows


def audit(data, timed, first, count):
    if count <= 0 or len(data) != count * len(LINES) * SAMPLE.size:
        raise ValueError("incomplete scan window")
    result = []
    records = SAMPLE.iter_unpack(data)
    for field in range(first, first + count):
        row = timed.get(field + 1)
        if row is None:
            raise ValueError("missing display callback")
        screen = (row["bank"], row["spriteHash"])
        colors = {}
        serials = []
        for line in LINES:
            f, l, blank, mask, _, req, bank, _, shown, _, applied, lo, hi, cram = next(records)
            if (f, l, blank) != (field, line, int(224 <= line < 262)):
                raise ValueError("unexpected field, scanline or blank flag")
            if bank > 1 or mask > 15:
                raise ValueError("invalid bank or interrupt mask")
            if line == 262:
                prior = bank
            if line <= 224 and (bank, (hi << 32) | lo) != screen:
                raise ValueError("display bank or contents disagree with callback")
            if line == 0:
                start = dict(field=field, mask=mask, request=req, bank=bank,
                             switched=prior != bank, shown=shown, applied=applied)
            if line < 224:
                serials.append((line, shown, applied))
            colors[line] = cram
        # FBCR requests an exchange. The software serial can advance while
        # scanout still uses the old bank. Exclude both blanking boundaries.
        start["visible_serial_changes"] = [
            [a, b, s, t, u, v]
            for (a, s, u), (b, t, v) in zip(serials, serials[1:])
            if (s, u) != (t, v)]
        # Keep the two blanking boundaries separate. Include intermediate
        # visible samples to catch colors changed and restored in one field.
        start["intervals"] = [[a, b, n] for a, b in zip(LINES, LINES[1:])
                              if (n := changed(colors[a], colors[b]))]
        result.append(start)
    return result


def report(folder, first, count):
    with (folder / "timed.tsv").open(encoding="ascii") as stream:
        timed = {row["field"]: row for row in active_rows(stream, 900)}
    return audit((folder / "scan836.bin").read_bytes(), timed, first, count)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--first", type=int, default=7095)
    cli.add_argument("--count", type=int, default=96)
    args = cli.parse_args()
    print(json.dumps([row for row in report(args.folder, args.first, args.count)
                      if row["intervals"] or row["visible_serial_changes"]], indent=2))
