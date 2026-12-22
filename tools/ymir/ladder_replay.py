"""Compare a cold ladder run with an archived fatal replay.

This checks route identity and subsequent samples only. Pin the disc and
runner separately and require instruction evidence for the repaired branch.
"""
import argparse
import json
from pathlib import Path
import struct

import ladder_controls
from ladder_attempts import COLUMNS
from ladder_fatal import decode
from ladder_progress import report as progress


def capture(folder):
    audit = ladder_controls.report(folder)
    count = audit["checked"]
    with (folder / "pads.bin").open("rb") as source:
        pads = list(struct.iter_unpack("<III", source.read(12 * count)))
    if len(pads) != count or pads[-1][0] != audit["through_field"]:
        raise ValueError("changed pads")

    def lines(name):
        data = (folder / name).read_bytes()
        if audit["closed"] and not data.endswith(b"\n"):
            raise ValueError("truncated " + name)
        return data[:data.rfind(b"\n")+1].decode().splitlines()

    state = []
    for line in lines("state.txt"):
        index = int(line.split()[0])
        if index < 1 or (audit["closed"] and index > count):
            raise ValueError("state outside pad timeline")
        if index <= count:
            state.append(line)
    header, *rows = lines("ladder.tsv")
    if header.split() != COLUMNS:
        raise ValueError("unexpected ladder header")
    index = {p[0]: p[1:] for p in pads}
    samples = []
    for line in rows:
        row = tuple(map(int, line.split()))
        if len(row) != len(COLUMNS) or (samples and row[0] <= samples[-1][0]):
            raise ValueError("invalid sample")
        if row[0] > pads[-1][0] and not audit["closed"]:
            break
        if index.get(row[0]) != (row[1], row[-1]):
            raise ValueError("sample differs from pads")
        samples.append(row)
    if not samples:
        raise ValueError("missing samples")
    return pads, samples, state


def compare(control, trial, stop):
    pads, samples, states = control
    new, rows, events = trial
    if stop <= pads[-1][0] or samples[-1][2] != 8:
        raise ValueError("expected a fatal during a fight")
    fights = [s.split() for s in states if s.split()[1] == "FIGHT"]
    if not fights:
        raise ValueError("missing fight")
    idx, _, stage, team, wins = fights[-1]
    chars = list(map(int, team.removeprefix("chars=").split(",")))
    entry = int(idx)
    if not 1 <= entry <= len(pads) or len(chars) != 4 or any(not 0 <= c <= 255 for c in chars):
        raise ValueError("invalid fight")
    first = pads[entry-1][0]
    attempt = [r for r in samples if r[0] >= first]
    if not attempt or attempt[0][0] != first:
        raise ValueError("missing entry")
    identity = (8, int(wins.removeprefix("won=")), int(stage.removeprefix("stage=")),
                chars[1] << 16 | chars[3])
    if any((*r[2:5], r[9]) != identity for r in attempt):
        raise ValueError("unmatched fight")
    info = dict(stop=stop, stage=identity[2], wins=identity[1], chars=chars, entry=first)
    for name, old, fresh in (("pads", pads, [p for p in new if p[0] < stop]),
                             ("samples", samples, [r for r in rows if r[0] < stop]),
                             ("state", states, [s for s in events if int(s.split()[0]) <= len(pads)])):
        for i, (a, b) in enumerate(zip(old, fresh), 1):
            if a != b:
                return dict(info, result="different", stream=name, index=i, old=a, new=b)
        if len(old) != len(fresh):
            result = "incomplete" if new[-1][0] < pads[-1][0] else "different"
            return dict(info, result=result, stream=name, index=min(len(old), len(fresh))+1)
    # A mode change at the original stop cannot be skipped on re-entry.
    if any((*r[2:5], r[9]) != identity for r in rows if r[0] == stop):
        return dict(info, result="check_transition")
    following = [r for r in rows if r[0] > stop]
    # Two subsequent fight samples establish progression, never a clear.
    if len(following) < 2:
        return dict(info, result="prefix_only", checked=len(pads))
    # The controls audit reconciles MODE with progress independently of
    # ladder.tsv. Sparse detail rows can hide an exit and identical re-entry.
    through = following[1][0]
    for event in events:
        index, kind, *_ = event.split()
        if kind in ("MODE", "FIGHT") and int(index) > len(pads):
            if int(index) > len(new):
                raise ValueError("transition beyond pads")
            if new[int(index) - 1][0] <= through:
                return dict(info, result="check_transition", checked=len(pads))
    if any((*r[2:5], r[9]) != identity for r in following[:2]) or following[0][1] == following[1][1]:
        return dict(info, result="check_transition", checked=len(pads))
    return dict(info, result="matched_prefix_and_progress", checked=len(pads),
                fields=[r[0] for r in following[:2]])


def partner_at_stop(reference, sym, slots, group):
    """Read the actor and partner identity from both original fatal snapshots."""
    import ladder_dump
    snapshots = ladder_dump.inspect(reference, sym, slots)
    start = ladder_dump.symbols(sym.read_text().splitlines())["RAMB"]
    identities = []
    for phase, name in (("first", "fatal"), ("stopped", "stopped")):
        snap = snapshots[phase]
        ctx = snap["scheduler"]
        held = [r for r in ctx["current"] if r["group"] == group]
        resident = [r for r in snap["resident"] if r["group"] == group]
        if (len(held) != 1 or len(resident) != 1 or ctx["irq"] or snap["mode"] != 8
                or ctx["task"] < 0 or held[0]["slot"] != resident[0]["slot"]):
            raise ValueError("expected an active partner overlay")
        data = (reference / (name + ".wram-high")).read_bytes()
        ram = data[start:start+65536]
        actor = snap["regs"]["a6"] & 0xffffff
        a = actor & 0xffff
        if actor >> 16 != 0xff or len(ram) != 65536 or a + 0x44 > len(ram):
            raise ValueError("partner outside work RAM")
        p1, p2 = struct.unpack_from(">HH", ram, 0x40d8)
        side = ram[a+2]
        helper = struct.unpack_from(">H", ram, a+0x24)[0]
        if side > 1 or ram[a] != 1 or (p1, p2)[side] != helper:
            raise ValueError("inactive or mismatched partner")
        identities.append(dict(stage=snap["stage"], won=snap["won"], cur=ctx["task"],
                               slot=held[0]["slot"], base=resident[0]["base"],
                               held=held[0]["count"], irq=0, a6=actor,
                               index=struct.unpack_from(">H", ram, a+6)[0],
                               p1helper=p1, p2helper=p2, live=1, side=side, helper=helper,
                               sequence=struct.unpack_from(">I", ram, a+0x34)[0],
                               frameptr=struct.unpack_from(">I", ram, a+0x40)[0]))
    if identities[0] != identities[1] or snapshots["detail_changed"]:
        raise ValueError("partner or failure changed after the stop")
    return snapshots["first"], identities[0]


def partner_branch(match, fatal, identity, rows, steps):
    """Require a contiguous trace for this actor and the independently linked instructions.

    Each step is (offset within the overlay, opcode, expected register values).
    Rows from other actors or tasks must never be filtered out between steps.
    """
    if (match["result"] != "matched_prefix_and_progress" or match["stop"] != fatal["field"]
            or match["stage"] != identity["stage"] or match["wins"] != identity["won"]):
        raise ValueError("missing matched fight progression")
    if not steps or any(offset < 0 or offset & 1 or not 0 <= op <= 65535
                        for offset, op, _ in steps):
        raise ValueError("invalid branch steps")
    if any(a["field"] > b["field"] for a, b in zip(rows, rows[1:])):
        raise ValueError("unordered trace")
    base = identity["base"]
    first = base + steps[0][0]
    starts = [j for j, r in enumerate(rows)
              if abs(r["field"] - fatal["field"]) <= 1 and r["pc"] & 0xfffffff == first
              and r["index"] == identity["index"]]
    if len(starts) != 1 or starts[0] + len(steps) > len(rows):
        raise ValueError("missing or ambiguous branch")
    begin = starts[0]
    field = rows[begin]["field"]
    for j, (offset, op, registers) in enumerate(steps):
        row = rows[begin+j]
        if (row["field"] > field + 1 or row["field"] >= match["fields"][0]
                or row["pc"] & 0xfffffff != base + offset or row["op"] != op
                or any(row.get(k) != v for k, v in identity.items())
                or any(row.get(k) != v for k, v in registers.items())):
            raise ValueError(f"branch mismatch at step {j}")
    return field


def _progress_rows(folder, capture_data):
    """Check both observer cadences before comparing progress-only records."""
    from ladder_boss import merged
    from ladder_progress import HEADER

    pads, samples, _ = capture_data
    header, *lines = (folder / "progress.tsv").read_text().splitlines()
    if header.split() != HEADER:
        raise ValueError("unexpected progress header")
    events = [tuple(map(int, line.split())) for line in lines]
    merged(events, (r[:9] + r[-1:] for r in samples), pads)
    return events


def _confirm_progress(reference, trial, original, candidate, match):
    """Keep diagnostic mismatches available even for interrupted trials."""
    if match["result"] != "matched_prefix_and_progress":
        return match
    if (trial / "fatal.tsv").exists() or progress(trial)["exit"] not in (0, 3):
        raise ValueError("strict progress requires a closed nonfatal trial")
    before = _progress_rows(reference, original)
    events = _progress_rows(trial, candidate)
    after = [r for r in events if r[0] < match["stop"]]
    if before != after:
        index = next((i for i, pair in enumerate(zip(before, after), 1)
                      if pair[0] != pair[1]), min(len(before), len(after))+1)
        return dict(match, result="different", stream="progress", index=index)
    identity = (8, match["wins"], match["stage"])
    if any(r[2:5] != identity for r in events
           if match["stop"] <= r[0] <= match["fields"][1]):
        return dict(match, result="check_transition")
    return match


def report(reference, trial):
    for folder in (reference, trial):
        if any((folder / name).exists() for name in ("controller1645.tsv", "held1653.tsv",
                                                    "replay1637.tsv")):
            raise ValueError("diagnostic controller trace requires separate applied-input checks")
    if reference.resolve() == trial.resolve() or progress(reference)["exit"] != 1:
        raise ValueError("need an independent fatal control")
    original = capture(reference)
    fatal = decode((reference / "fatal.tsv").read_text().splitlines(), original[0][-1][0])
    candidate = capture(trial)
    match = compare(original, candidate, fatal["first"]["field"])
    if match["result"] == "matched_prefix_and_progress":
        # A sparse snapshot after the stop can contradict both follow-up
        # samples without a MODE edge. Keep early diagnostic mismatches.
        for folder in (reference, trial):
            ladder_controls.report(folder, require_wins=True)
    return _confirm_progress(reference, trial, original, candidate, match)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.reference, args.trial)))
