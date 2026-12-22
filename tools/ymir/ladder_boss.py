"""Check sampled boss health and ending order from one power-on ladder.

An observed refill is bounded by two samples. No proof of artwork, clock
resumption, hit attribution, field rate or hardware qualification follows.
"""
import argparse
import json
from pathlib import Path
import struct

from ladder_attempts import COLUMNS
import ladder_controls
import ladder_progress


def merged(progress, ladder, pads):
    """Reconcile both Ymir streams against the full observed input timeline."""
    def ordered(rows):
        last = 0
        result = {}
        for row in rows:
            if len(row) != 10 or row[0] <= last:
                raise ValueError("invalid sample order or width")
            last = row[0]
            result[last] = tuple(row)
        return result

    events, details = ordered(progress), ordered(ladder)
    last = 0
    earlier = mode = wins = None
    boss = False
    rows = []
    for field, counter, pad in pads:
        if field <= last or earlier == counter or not 0 <= counter <= 65535:
            raise ValueError("invalid pad timeline")
        last, earlier = field, counter
        event, detail = events.pop(field, None), details.pop(field, None)
        if event and detail and event != detail:
            raise ValueError("conflicting samples")
        row = event or detail
        if row and (row[1], row[-1]) != (counter, pad):
            raise ValueError("counter or pad mismatch")
        new, won = row[2:4] if row else (mode, wins)
        if new is None:
            raise ValueError("missing opening")
        boss |= new == 8 and won == 7
        if bool(event) != (mode != new or wins != won or field % 1200 == 0):
            raise ValueError(f"progress sample mismatch at {field}")
        if bool(detail) != (mode != new or counter % (6 if boss else 60) == 0):
            raise ValueError(f"ladder sample mismatch at {field}")
        mode, wins = new, won
        if row:
            rows.append(row)
    if events or details:
        raise ValueError("sample outside input stream")
    return rows


def check(rows):
    """Use only the winning attempt. Reject partial or ambiguous evidence."""
    rows = [tuple(r) for r in rows]
    summary = ladder_progress.check(rows, 0)
    award = summary["win_fields"][-1]
    starts = [i for i, r in enumerate(rows) if i and r[2:4] == (8, 7)
              and rows[i-1][2] == 4 and r[0] < award]
    if not starts:
        raise ValueError("missing boss entry")
    fight = [r for r in rows[starts[-1]:] if r[0] <= award]
    if any(r[2] != 8 or r[4] != 9 or not 0 <= r[7] <= 144 for r in fight):
        raise ValueError("invalid boss window")
    if fight[-1][7] != 0:
        raise ValueError("no zero health at award")
    # The arcade reference retains stage 9 and zero body HP until mode 28.
    # A different post-award state needs review before accepting this route.
    if any(r[0] > award and r[2] == 8 and (r[4] != 9 or r[7] != 0) for r in rows):
        raise ValueError("unexpected post-award boss state")
    full = next((i for i, r in enumerate(fight) if r[7] == 144), None)
    if full is None:
        raise ValueError("missing initial full bar")
    # An extra increase or a small heal needs review.
    increases = [i for i in range(full+1, len(fight)) if fight[i][7] > fight[i-1][7]]
    if len(increases) != 1:
        raise ValueError("missing or ambiguous refill")
    refill = increases[0]
    before, after = fight[refill-1:refill+1]
    if not (0 < before[7] < 96 and after[7] == 144):
        raise ValueError("unconfirmed refill")
    second = next((r for r in fight[refill+1:] if 0 < r[7] < 144), None)
    if not second:
        raise ValueError("no observed second bar damage")
    return dict(attempts=len(starts), entry=fight[0][0], full=fight[full][0],
                refill_window=[before[0], after[0]], hp_before=before[7],
                second_damage=second[0], award=award,
                ending=[next(r[0] for r in rows if r[2] == mode)
                        for mode in summary["ending_modes"]])


def report(folder):
    status = ladder_progress.report(folder)
    if not status["sequence_only"] or not ladder_controls.report(folder, require_wins=True)["closed"]:
        raise ValueError("need a closed winning ladder")

    def read(name, header):
        data = (folder / name).read_bytes()
        if not data.endswith(b"\n"):
            raise ValueError("truncated " + name)
        columns, *lines = data.decode().splitlines()
        if columns.split() != header:
            raise ValueError("wrong header")
        for line in lines:
            row = tuple(map(int, line.split()))
            if len(row) != len(header):
                raise ValueError("wrong row width")
            yield row

    events = read("progress.tsv", ladder_progress.HEADER)
    details = list(read("ladder.tsv", COLUMNS))
    rows = (r[:9] + r[-1:] for r in details)
    pads = list(struct.iter_unpack("<III", (folder / "pads.bin").read_bytes()))
    timeline = merged(events, rows, pads)
    result = check(timeline)
    if pads[-1][0] != result["ending"][-1]:
        raise ValueError("samples after mandatory return")
    with (folder / "state.txt").open() as state:
        entries = fight_entries(pads, details, state)
    # This is the fixed-pick qualification route, not a general roster rule.
    if any(e["p1"] != entries[0]["p1"] for e in entries):
        raise ValueError("changed fixed P1 team")
    # The reserve changes during Onslaught's attacks. Only check the body ID.
    for row in details:
        if result["entry"] <= row[0] <= result["ending"][0]:
            if row[9] >> 16 != 34:
                raise ValueError("unexpected boss identity")
            if row[0] == result["ending"][0] and row[7] != 0:
                raise ValueError("boss health restored at ending entry")
    attempts = boss_attempts(timeline, details, entries)
    phase_counts(pads, timeline, attempts)
    return result


def opponent_rows(program):
    """Read the 32 schedules used at c4fc from a local mvscur1 program dump."""
    import hashlib

    with program.open("rb") as source:
        source.seek(0xe33ce)
        table = source.read(512)
    if hashlib.sha256(table).hexdigest() != "8b29910e5f97ea0cb20807a2dc27d6cf7794cf873af6e49ad2b3c5c5c6136e65":
        raise ValueError("wrong opponent table")
    return [list(zip(table[i:i+8], table[i+8:i+16])) for i in range(0, 512, 16)]


def schedule(entries, table):
    """Return all rows consistent with the CPU teams in their original order."""
    candidates = list(range(len(table)))
    previous = -1
    opening = None
    for wins, team in entries:
        if not 0 <= wins <= 7 or wins-previous not in (0, 1):
            raise ValueError("unexpected win index")
        candidates = [i for i in candidates if table[i][wins] == team]
        if not candidates:
            raise ValueError("no common opponent schedule")
        if opening is None:
            opening = candidates
        previous = wins
    if opening is None:
        raise ValueError("missing fight")
    return dict(opening=opening, candidates=candidates)


def fight_entries(pads, samples, state):
    """Cross-check the interleaved fighter IDs against team words at each entry."""
    import re

    starts = []
    mode = None
    for row in samples:
        if row[2] == 8 and mode != 8:
            if mode != 4:
                raise ValueError("missing selection")
            starts.append(row)
        mode = row[2]
    fights = []
    picks = None
    last = 0
    for line in state:
        parts = line.split()
        if len(parts) < 2 or not last <= int(parts[0]) <= len(pads) or int(parts[0]) < 1:
            raise ValueError("bad state timeline")
        last = int(parts[0])
        if parts[1] == "PICKS":
            if (picks is not None or len(fights) != 1 or last != fights[0]["sample"]
                    or len(parts) != 6 or any(not re.fullmatch(r"[\da-fA-F]{4}", s) for s in parts[2:])):
                raise ValueError("bad opening picks")
            picks = tuple(int(s, 16) for s in parts[2:])
            if picks != fights[0]["p1"] + fights[0]["p2"]:
                raise ValueError("opening picks disagree with actors")
        elif parts[1] == "FIGHT":
            if len(fights) >= len(starts):
                raise ValueError("extra fight")
            row = starts[len(fights)]
            if (len(parts) != 5 or parts[2] != f"stage={row[4]}" or parts[4] != f"won={row[3]}"
                    or not parts[3].startswith("chars=") or pads[last-1] != (row[0], row[1], row[-1])):
                raise ValueError("fight disagrees with ladder")
            actors = tuple(map(int, parts[3][6:].split(",")))
            if (len(actors) != 4 or any(not 0 <= x <= 255 for x in actors)
                    or actors[1] << 16 | actors[3] != row[9]):
                raise ValueError("opponent disagrees with actors")
            fights.append(dict(sample=last, field=row[0], counter=row[1], stage=row[4],
                               wins=row[3], p1=actors[::2], p2=actors[1::2]))
    if picks is None or len(starts) != len(fights):
        raise ValueError("incomplete fight entries")
    return fights


def boss_attempts(rows, samples, entries):
    """Summarize attempts on a verified prefix, without qualifying a win.

    The seventh award is still part of the preceding fight. On retries
    the prior body's HP can persist until setup fills the first bar.
    """
    ladder_progress.check(rows)
    starts = {e["field"]: e for e in entries if e["wins"] == 7}
    bodies = {r[0]: r[9] >> 16 for r in samples}
    attempts = []
    current = None
    previous = None
    for row in rows:
        field, _, mode, won, stage, _, _, hp, misses, _ = row
        if current is not None and mode != 8:
            if current["award"] is None:
                if mode != 12 or won != 7:
                    raise ValueError("unexpected boss exit")
                current["loss"] = field
            current = None
        if mode == 8 and previous and previous[2] == 4 and won == 7:
            entry = starts.pop(field, None)
            if not entry or entry["stage"] != 9 or entry["p2"][0] != 34 or field not in bodies:
                raise ValueError("unmatched boss entry")
            current = dict(entry=field, full=None, refill_window=None, second_damage=None,
                           award=None, loss=None, initial_misses=misses, miss_intervals=[])
            attempts.append(current)
        if current is not None and current["award"] is None:
            if stage != 9 or not 0 <= hp <= 144 or bodies.get(field, 34) != 34:
                raise ValueError("unexpected boss sample")
            if field != current["entry"]:
                if misses < previous[8]:
                    raise ValueError("boss miss counter decreased")
                if misses > previous[8]:
                    current["miss_intervals"].append([previous[0], field, misses - previous[8]])
            if current["full"] is None:
                if hp == 144:
                    current["full"] = field
            elif hp > previous[7]:
                if current["refill_window"] or not (0 < previous[7] < 96 and hp == 144):
                    raise ValueError("ambiguous boss refill")
                current["refill_window"] = [previous[0], field]
            elif current["refill_window"] and current["second_damage"] is None and 0 < hp < 144:
                current["second_damage"] = field
            if won == 8:
                if hp or not current["second_damage"]:
                    raise ValueError("unconfirmed boss award")
                current["award"] = field
            current.update(last=field, hp=hp, misses=misses)
        previous = row
    if starts:
        raise ValueError("unused boss entry")
    return attempts


def phase_counts(pads, rows, attempts):
    """Attach raw-counter intervals to verified attempts. No picture inference."""
    # The runner samples a change, possibly several counter steps, once per field.
    index = {f: i for i, (f, _, _) in enumerate(pads)}
    empty = {r[0] for r in rows if r[2] == 8 and r[5] == r[6] == 0}
    for attempt in attempts:
        full = attempt["full"]
        for key in ("flat_miss_window", "last_live_sample", "zero_bracket",
                    "before_zero_bracket", "terminal_zero_samples", "exit_field_bounds"):
            attempt.pop(key, None)
        segments = attempt["intervals"] = {}
        if full is None:
            continue
        stop = attempt["loss"] or attempt["award"] or attempt["last"]
        if full not in index or stop not in index or stop < full:
            raise ValueError("missing phase endpoint")
        start = full

        def interval(start, end):
            if start not in index or end not in index or not full <= start <= end <= stop:
                raise ValueError("bad phase endpoint")
            a, b = index[start], index[end]
            counts = gap = 0
            for i in range(a, b):
                field, counter, _ = pads[i]
                next_field, new, _ = pads[i+1]
                delta = (new - counter) & 65535
                if not 0 < delta < 32768 or field >= next_field:
                    raise ValueError("invalid boss counter change")
                counts += delta
                gap = max(gap, next_field - field)
            return dict(start=start, end=end, fields=end-start,
                        changes=b-a, steps=counts, max_gap=gap)

        def measure(name, end):
            nonlocal start
            stats = interval(start, end)
            if end > start:
                segments[name] = stats
            start = end

        if attempt["refill_window"]:
            before, after = attempt["refill_window"]
            measure("first_bar", before)
            measure("refill", after)
            if attempt["second_damage"]:
                measure("to_second_hit", attempt["second_damage"])
                # This interval overlaps the phase totals. Break on any
                # double-zero P1 sample, including a possible tag transition.
                best = None
                first = misses = None
                for row in rows:
                    field = row[0]
                    if field < start:
                        continue
                    if field > attempt["last"]:
                        break
                    if field in empty or row[7] == 0:
                        first = None
                    elif first is None or misses != row[8]:
                        first, misses = field, row[8]
                    elif best is None or field - first > best[1] - best[0]:
                        best = first, field
                attempt["flat_miss_window"] = interval(*best) if best else None
        # Do not interpret a temporary zero during setup or tag as a defeat.
        if attempt["loss"] and attempt["last"] in empty:
            zero = attempt["last"]
            last_live = None
            samples = 0
            for row in reversed(rows):
                if row[0] > zero:
                    continue
                if row[0] < start:
                    break
                if row[2] != 8 or any(not 0 <= hp <= 144 for hp in row[5:7]):
                    raise ValueError("invalid player health sample during defeat")
                if row[0] not in empty:
                    last_live = row[0]
                    break
                samples += 1
                zero = row[0]
            # The last observed survivor and first terminal double-zero
            # bracket a transition. Do not count that gap as confirmed play.
            # Keep to_zero for existing consumers. These windows overlap it.
            attempt["last_live_sample"] = last_live
            attempt["terminal_zero_samples"] = samples
            # Bound the time to observed mode exit assuming the sampled
            # terminal zeros persist. No inference of an exact KO field.
            attempt["exit_field_bounds"] = dict(
                from_first_zero=stop-zero,
                from_last_live=None if last_live is None else stop-last_live)
            attempt["zero_bracket"] = interval(last_live, zero) if last_live is not None else None
            attempt["before_zero_bracket"] = (interval(start, last_live)
                                              if last_live is not None else None)
            measure("to_zero", zero)
            measure("zero_to_exit", stop)
            continue
        measure("remaining", stop)


def opponent_report(folder, program, *, attempts=False):
    """P1 versus CPU. Live reports describe only the common flushed prefix."""
    import ladder_replay

    pads, samples, state = ladder_replay.capture(folder)
    # The detailed stream alone cannot detect a dropped entry at the end.
    data = (folder / "progress.tsv").read_bytes()
    header, *lines = data[:data.rfind(b"\n")+1].decode().splitlines()
    if header.split() != ladder_progress.HEADER:
        raise ValueError("wrong progress columns")
    progress = [tuple(map(int, line.split())) for line in lines if int(line.split()[0]) <= pads[-1][0]]
    rows = merged(progress, (row[:9] + row[-1:] for row in samples), pads)
    entries = fight_entries(pads, samples, state)
    result = schedule(((e["wins"], e["p2"]) for e in entries), opponent_rows(program))
    if attempts:
        result["boss_attempts"] = boss_attempts(rows, samples, entries)
        phase_counts(pads, rows, result["boss_attempts"])
    return dict(**result, through_field=pads[-1][0], fights=entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--opponents", type=Path, metavar="PROG_BIN",
                        help="inspect P1 vs CPU schedules instead of checking a boss clear")
    parser.add_argument("--attempts", action="store_true", help="include sampled Stage 9 attempts with --opponents")
    args = parser.parse_args()
    if args.attempts and not args.opponents:
        parser.error("--attempts requires --opponents")
    result = (opponent_report(args.folder, args.opponents, attempts=args.attempts)
              if args.opponents else report(args.folder))
    print(json.dumps(result))
