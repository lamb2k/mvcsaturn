"""Summarize active Ymir timed.tsv samples. Run with one or more file paths.

Request overlap is sampled at the start of each field interval. It cannot
prove a masked wait. pic counts VDP1 requests. pixels counts full screen
changes including the HUD. playfield counts changes to a cropped hash. Optional bank and spriteHash columns track actual VDP1
display bank switches and framebuffer changes. None proves fresh gameplay.
For every long gap, report movement of the other clocks too. Deltas include
the closing edge. Changes inside the gap exclude it.
"""
import argparse
from collections import Counter
import csv
import json
from math import ceil
from itertools import groupby
from pathlib import Path


def pending(row):
    if row["req"] != 1:
        return "none"
    for flag, kind in ((0x4000, "pack"), (0x2000, "fill"), (0x8000, "piece")):
        if row["rom"] & flag:
            return kind
    return "overlay"


# Cumulative diagnostics. The initial value includes loading and intro work.
# Source columns in the Classic observer are abbreviated. See gfx_dbg.h
# (nmiss_total, refused_cmds) and mvc_audio.h (sfx_missing, music_dropped).
COUNTERS = {"scroll_missing": "scroll_missing", "tiles": "sprite_tile_misses",
            "refused": "refused_commands", "miss": "sfx_missing",
            "dropped": "music_dropped", "fills": "fills"}


def counters(rows, key):
    events = []
    for a, b in zip(rows, rows[1:]):
        delta = b[key] - a[key]
        if delta:
            events.append(dict(field=b["field"], delta=delta, pending=pending(a)))
    return dict(initial=rows[0][key], final=rows[-1][key],
                delta=rows[-1][key] - rows[0][key], events=events)


def active_rows(lines, fields, *, descriptors=False):
    rows = []
    reader = csv.DictReader(lines, delimiter=" ")
    observer = {"bank", "spriteHash", "callbacks"}
    present = observer.intersection(reader.fieldnames or ())
    if present and present != observer:
        raise ValueError("incomplete display observer")
    for raw in reader:
        if not int(raw["active"]):
            if rows:
                raise ValueError("active marker reset")
            continue
        row = {k: int(raw[k]) for k in ("field", "active", "req", "rom", "tick", "pic", "pcm_frames")}
        if descriptors and {"cap", "dst"} <= raw.keys():
            row.update(cap=int(raw["cap"]), dst=int(raw["dst"]))
        if "cap" in raw and pending(row) == "fill":
            cap = int(raw["cap"])
            if not 0 <= cap < 2**32:
                raise ValueError("invalid fill descriptor")
            row["cap"] = cap
        for key in COUNTERS:
            if key in raw:
                row[key] = int(raw[key])
                if row[key] < 0 or (rows and row[key] < rows[-1][key]):
                    raise ValueError(f"{key} reset or wrap")
        if "gf" in raw:
            # Raw 0x448a is a separate 16-bit counter. Keep its gaps distinct
            # from the port's filtered 0x4114 deltas, including catch-up fields.
            value = int(raw["gf"])
            if not 0 <= value <= 65535:
                raise ValueError("invalid game counter")
            if rows:
                step = (value - rows[-1]["gf"]) & 65535
                if step >= 32768:
                    raise ValueError("game counter reset or ambiguous wrap")
                value = rows[-1]["gf"] + step
            row["gf"] = value
        for k in ("playfield", "pixels"):
            row[k] = int(raw[k], 16)
        if present:
            for k in observer:
                row[k] = int(raw[k])
            if row["bank"] not in (0, 1) or not 0 <= row["spriteHash"] < 2**64:
                raise ValueError("invalid display bank or framebuffer hash")
            if rows and row["callbacks"] != rows[-1]["callbacks"] + 1:
                raise ValueError("expected one display callback per field")
        if not rows:
            origin = row["active"]
        if row["active"] != origin or row["field"] != origin + len(rows):
            raise ValueError("missing, duplicate or misaligned active sample")
        if rows and any(row[k] < rows[-1][k] for k in ("tick", "pic", "pcm_frames")):
            raise ValueError("counter reset or wrap")
        rows.append(row)
        if len(rows) == fields + 1:
            break
    if fields < 60 or len(rows) != fields + 1:
        raise ValueError("need a complete window of at least 60 intervals")
    return rows


def fill_spans(rows):
    """Consecutive samples, not a count of physical reads."""
    def descriptor(r):
        if pending(r) == "fill" and "cap" in r:
            return r["rom"], r["cap"]

    for pair, group in groupby(rows, descriptor):
        if pair is None:
            continue
        samples = list(group)
        sector, cap = pair
        yield dict(start=samples[0]["field"], end=samples[-1]["field"] + 1,
                   group=hex(sector), offset=cap >> 16, size=cap & 65535)


def bounded_gaps(edges, minimum=10):
    """Weight complete gaps by elapsed fields, including both short and long gaps.

    Supply only observed event fields, once each even for multi-step changes.
    Do not insert artificial events at the ends of the observation window.
    """
    if type(minimum) is not int or minimum < 1:
        raise ValueError("invalid gap threshold")
    previous = None
    count = elapsed = long_count = long_fields = 0
    for field in edges:
        if type(field) is not int or field < 0 or (previous is not None and field <= previous):
            raise ValueError("invalid event order")
        if previous is not None:
            gap = field - previous
            count += 1
            elapsed += gap
            if gap >= minimum:
                long_count += 1
                long_fields += gap
        previous = field
    return dict(minimum=minimum, gaps=count, fields=elapsed, long_gaps=long_count,
                long_fields=long_fields, fraction=long_fields / elapsed if elapsed else None)


def metric(rows, key, seconds):
    values = [0]
    edges = [0]
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        delta = b[key] - a[key]
        values.append(values[-1] + (delta if key in ("tick", "gf", "pic") else int(delta != 0)))
        if delta:
            edges.append(i)
    bounded = bounded_gaps(edges[1:])
    end = len(rows) - 1
    if edges[-1] != end:
        edges.append(end)
    gaps = []
    long = []
    for i, j in zip(edges, edges[1:]):
        gaps.append(j - i)
        if j - i >= 3:
            span = rows[i:j]
            long.append(dict(start=rows[i]["field"], end=rows[j]["field"], fields=j-i,
                             clipped_start=i == 0, clipped_end=j == end and values[j] == values[j-1],
                             ticks=rows[j]["tick"]-rows[i]["tick"],
                             requests=rows[j]["pic"]-rows[i]["pic"],
                             screen_changes_inside=sum(x["pixels"] != y["pixels"]
                                                       for x, y in zip(span, span[1:])),
                             pending=Counter(map(pending, span)),
                             fill_spans=list(fill_spans(span)),
                             groups=Counter(hex(r["rom"]) for r in span if r["req"] == 1)))
            if "gf" in rows[0]:
                long[-1]["gf_delta"] = rows[j]["gf"] - rows[i]["gf"]
                long[-1]["gf_inside"] = rows[j-1]["gf"] - rows[i]["gf"]
            if "spriteHash" in rows[0]:
                long[-1]["sprite_changes_inside"] = sum(
                    a["spriteHash"] != b["spriteHash"] for a, b in zip(span, span[1:]))
    low, pos = min((values[i+60] - values[i], i) for i in range(end - 59))
    return dict(total=values[-1], bounded=bounded, per_pcm_second=round(values[-1]/seconds, 3),
                extra_in_same_field=sum(max(0, b-a-1) for a, b in zip(values, values[1:])),
                min60=low, min60_start=rows[pos]["field"], max_gap=max(gaps),
                p95_gap=sorted(gaps)[ceil(.95*len(gaps))-1], gaps=long)


def display_flow(rows):
    """Separate repeated sprite content from bank holds and crop-only changes.

    Compare request edges to the next callback, excluding the unpaired ends.
    A mismatch is a timing observation, not proof of a lost request.
    """
    totals = Counter()
    repeated = []
    for i, (a, b) in enumerate(zip(rows, rows[1:]), 1):
        bank = a["bank"] != b["bank"]
        sprite = a["spriteHash"] != b["spriteHash"]
        crop = a["playfield"] != b["playfield"]
        totals["bank_repeat_content"] += bank and not sprite
        totals["same_bank_content_changed"] += sprite and not bank
        totals["crop_only"] += crop and not sprite
        totals["sprite_only"] += sprite and not crop
        totals["both_changed"] += sprite and crop
        if bank and not sprite:
            repeated.append(b["field"])
        if i + 1 < len(rows):
            requested = b["pic"] > a["pic"]
            switched = b["bank"] != rows[i+1]["bank"]
            totals["request_no_next_switch"] += requested and not switched
            totals["switch_no_prior_request"] += switched and not requested
    return dict(totals, paired_intervals=len(rows)-2, repeated_fields=repeated)


def report(lines, fields):
    rows = active_rows(lines, fields)
    seconds = (rows[-1]["pcm_frames"] - rows[0]["pcm_frames"]) / 44100
    if seconds <= 0:
        raise ValueError("missing 44.1 kHz PCM clock")
    metrics = ["tick", "pic", "pixels", "playfield"]
    if "gf" in rows[0]:
        metrics.append("gf")
    if "bank" in rows[0]:
        metrics.extend(("bank", "spriteHash"))
    flow = {"display_flow": display_flow(rows)} if "bank" in rows[0] else {}
    return dict(start=rows[0]["field"], fields=fields, pcm_seconds=seconds, **flow,
                pending=Counter(map(pending, rows[:-1])),
                counters={name: counters(rows, k) for k, name in COUNTERS.items() if k in rows[0]},
                **{k: metric(rows, k, seconds) for k in metrics})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--fields", type=int, default=900)
    args = parser.parse_args()
    for path in args.paths:
        with path.open() as f:
            print(json.dumps(dict(path=str(path), **report(f, args.fields))))

