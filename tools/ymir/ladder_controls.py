"""Check the MVC1352 P1 bot's route against the Ymir runner's output words.

A bot index advances once per observed change of the raw game counter.
It is neither a field number nor an index into guest pad consumption.
"""
from pathlib import Path
import argparse
import json
import struct

from ladder_progress import HEADER, check


def map_p1(word, start):
    if word < 0 or word & ~0x3ff3:
        raise ValueError("unexpected input outside P1, coin or Start")
    # Ymir Button::Default, then directions and X Y Z A B C. Coin is ignored.
    value = 0xfff8
    for i, bit in enumerate((15, 14, 13, 12, 6, 5, 4, 10, 8, 9), 4):
        if word & (1 << i):
            value &= ~(1 << bit)
    return value & ~0x800 if start else value


def audit(progress, pads, edges, modes, *, closed):
    """Use the common flushed prefix live. A closed route holds its final word."""
    check(progress)
    by_field = {r[0]: r for r in progress}
    changes = {}
    for index, word in edges:
        if index <= next(reversed(changes), 0):
            raise ValueError("unordered route")
        map_p1(word, False)
        changes[index] = word
    events = {}
    previous = -1
    for index, old, new in modes:
        if index <= next(reversed(events), 0) or previous != old or old == new:
            raise ValueError("invalid bot transition")
        events[index] = new
        previous = new
    bound = min(len(pads), max(changes, default=0), max(events, default=0))
    if closed:
        if max(changes, default=0) > len(pads) or max(events, default=0) > len(pads):
            raise ValueError("bot advanced beyond pads")
        bound = len(pads)
    if not bound:
        raise ValueError("no common bot records")
    last = word = attacks = wraps = starts = 0
    mode = gf = None
    for i, (field, current, raw) in enumerate(pads[:bound], 1):
        if field <= last or current == gf or not 0 <= current <= 65535:
            raise ValueError(f"invalid sample at {field}")
        if gf is not None and (current - gf) % 65536 >= 32768:
            raise ValueError(f"invalid counter change at {field}")
        if gf is not None and current < gf:
            wraps += 1
        gf, last = current, field
        row = by_field.pop(field, None)
        if row and (row[1], row[-1]) != (current, raw):
            raise ValueError(f"progress mismatch at {field}")
        if row and row[2] != mode:
            mode, pulse = row[2], field
            if events.pop(i, None) != mode:
                raise ValueError(f"missing or shifted mode at {field}")
        if mode is None or i in events:
            raise ValueError(f"unmatched bot transition at {field}")
        word = changes.get(i, word)
        start = bool(word & 2)
        if mode in (0, 16):
            if field - pulse >= 160:
                pulse = field
            start = field - pulse < 12
        if raw != map_p1(word, start):
            raise ValueError(f"button mismatch at index {i}, field {field}")
        attacks += int(mode == 8 and bool(word & 0x3f00))
        starts += int(start)
    if by_field and (closed or min(by_field) <= last):
        raise ValueError("missing progress sample")
    return dict(checked=bound, through_field=last, raw_counter_wraps=wraps,
                fight_attack_samples=attacks, start_samples=starts, closed=closed)


def held_differences(control, trial, stop):
    """Compare runner output levels by field up to the exclusive fatal field.

    Use closed, audited pad streams starting together. Each sample holds
    until the next sample. The caller must establish both runs reached stop.
    This cannot prove what the guest consumed or qualify a replay.
    """
    if not control or not trial or not 0 < control[0][0] == trial[0][0] < stop:
        raise ValueError("missing common interval")
    indices = [0, 0]
    levels = [None, None]
    field = control[0][0]
    spans = []
    while field < stop:
        end = stop
        for arm, rows in enumerate((control, trial)):
            i = indices[arm]
            if i < len(rows) and rows[i][0] == field:
                _, count, raw = rows[i]
                if not 0 <= raw <= 65535 or not 0 <= count <= 65535:
                    raise ValueError("invalid pad record")
                levels[arm] = raw
                i += 1
                indices[arm] = i
            if i < len(rows):
                if rows[i][0] <= field:
                    raise ValueError("unordered pads")
                end = min(end, rows[i][0])
        if levels[0] != levels[1]:
            if spans and spans[-1][1] == field and spans[-1][2:] == tuple(levels):
                field = spans.pop()[0]
            spans.append((field, end, *levels))
        field = end
    return spans


def check_applied(reference, requests, trace, start, stop):
    """Check a closed [start, stop) runner replay against audited pad samples.

    The reference provides held levels. The bot writes on sample fields only.
    Between samples the runner retains its last applied level, even if that
    differed from the bot request. Initial levels must be known from both
    streams and any earlier overrides must already have expired.
    """
    if not 0 < start < stop:
        raise ValueError("invalid replay window")

    def levels(pads):
        previous = 0
        for field, count, word in pads:
            if field <= previous or not 0 <= count <= 65535 or not 0 <= word <= 65535:
                raise ValueError("invalid pad record")
            previous = field
            yield field, word

    def initial(pads):
        stream = iter(levels(pads))
        item = next(stream, None)
        if item is None or item[0] > start:
            raise ValueError("unknown initial level")
        while item and item[0] <= start:
            value = item[1]
            item = next(stream, None)
        return value, item, stream

    expected, ref, refs = initial(reference)
    pending, sample, samples = initial(requests)
    changed = 0
    first = None
    field = start
    for index, before, applied in trace:
        if index != field or field >= stop:
            raise ValueError("unexpected replay field")
        if ref and ref[0] == field:
            expected = ref[1]
            ref = next(refs, None)
        if sample and sample[0] == field:
            pending = sample[1]
            sample = next(samples, None)
        if before != pending or applied != expected:
            raise ValueError(f"controller mismatch at field {field}")
        if before != applied:
            if first is None:
                first = field
            changed += 1
        pending = applied
        field += 1
    if field != stop:
        raise ValueError("incomplete replay window")
    return dict(fields=stop-start, overrides=changed, first=first)


def report(folder, *, require_wins=False):
    closed = (folder.parent / (folder.name + ".exit")).exists()

    def lines(name):
        data = (folder / name).read_bytes()
        if closed and data and not data.endswith(b"\n"):
            raise ValueError("partial " + name)
        return data[:data.rfind(b"\n")+1].decode().splitlines()

    # Read progress last. It is flushed before each corresponding pad record.
    edges = [tuple(map(int, line.split())) for line in lines("route.txt")]
    modes = []
    awards = {}
    snapshots = {}
    for line in lines("state.txt"):
        fields = line.split()
        if len(fields) < 2:
            raise ValueError("incomplete bot state")
        if require_wins and fields[1] in ("S", "MODE"):
            index = int(fields[0])
            if index < max(next(reversed(snapshots), 0), modes[-1][0] if modes else 0):
                raise ValueError("backdated bot record")
        if fields[1] == "S" and require_wins:
            index = int(fields[0])
            if (index < 1 or index in snapshots or len(fields) < 4
                    or any(token.startswith(("mode=", "won=")) for token in fields[4:])
                    or not fields[2].startswith("mode=") or not fields[3].startswith("won=")):
                raise ValueError("invalid bot snapshot")
            snapshots[index] = int(fields[2][5:]), int(fields[3][4:])
        elif fields[1] == "MODE":
            if len(fields) < 5 or fields[3] != "->":
                raise ValueError("malformed bot transition")
            modes.append(tuple(int(fields[k]) for k in (0, 2, 4)))
            counts = [s[4:] for s in fields[5:] if s.startswith("won=")]
            if counts or require_wins:
                if len(counts) != 1 or len(counts[0]) != 1 or counts[0] not in "012345678":
                    raise ValueError("missing or invalid bot win count")
                awards[modes[-1][0]] = int(counts[0])
    data = (folder / "pads.bin").read_bytes()
    if closed and len(data) % 12:
        raise ValueError("partial pads")
    pads = list(struct.iter_unpack("<III", data[:len(data)//12*12]))
    header, *rows = lines("progress.tsv")
    if header.split() != HEADER:
        raise ValueError("unexpected header")
    progress = [list(map(int, row.split())) for row in rows]
    if closed and require_wins:
        check(progress, int((folder.parent / (folder.name + ".exit")).read_text()))
    result = audit(progress, pads, edges, modes, closed=closed)
    if snapshots:
        states = {r[0]: (r[2], r[3]) for r in progress}
        state = None
        for index, (field, _, _) in enumerate(pads[:result["checked"]], 1):
            state = states.get(field, state)
            if index in snapshots and snapshots.pop(index) != state:
                raise ValueError(f"bot snapshot mismatch at index {index}")
        if snapshots and closed:
            raise ValueError("bot snapshot beyond capture")
    # MODE records are one-based pad indices, not field numbers.
    wins = {row[0]: row[3] for row in progress}
    for index, count in awards.items():
        if index <= result["checked"] and wins.get(pads[index-1][0]) != count:
            raise ValueError(f"bot win count mismatch at index {index}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(report(parser.parse_args().folder)))
