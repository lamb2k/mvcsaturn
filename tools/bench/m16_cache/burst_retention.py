"""Compare first-read program retention using a 100-update observation tail."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import struct

from compare import LOAD, RECORD, measure, picture_changes, require, step_records
from drive_overlap import directory
from effect_delays import effects, changes
from fight_budget import measure as drive
from opening_programs import requests
from park_check import music
from partner_preload import check_origin
from preload_tiles import compare_tiles
from slot_pressure import directory as programs
from sparse_trial import counters, underruns


def holds(data, fields, focus):
    """Charge holds by onset, using the tail to see the next displayed picture."""
    start, stop = fields[5], fields[4000]
    edges = []
    frames = picture_changes(data, start, fields[-1], edges=edges)
    require(edges[0] < 30 and (frames[-1] >= stop or
            (len(fields) == 4001 and edges[-1] < 30)), "Unresolved picture boundary")
    long = [(a, b) for a, b in zip(frames, frames[1:]) if a < stop and b-a >= 30]
    return dict(count=len(long), fields=sum(b-a for a, b in long),
                peak=max((b-a for a, b in long), default=0),
                crossing=[(a, b) for a, b in long if b > stop],
                focus=[(bisect_right(fields, a)-1, a, b, b-a) for a, b in long
                       if a < fields[focus+1] and b > fields[focus]])


def closed_programs(raw, end):
    # The 100-step tail can end inside a nested program. Compare calls up to
    # update 4000 only, and still require balanced calls and transfers there.
    lines = raw.splitlines(keepends=True)
    cutoff = len(lines)
    for i, line in enumerate(lines):
        row = line.split(b"\t")
        require(len(row) == 20, "Bad slot record")
        field, step = map(int, row[:2])
        require((field < end) == (step <= 4000), "Program crosses window boundary")
        if field >= end:
            cutoff = min(i, cutoff)
        else:
            require(cutoff == len(lines), "Nonterminal program tail")
    return b"".join(lines[:cutoff]), len(lines)-cutoff


def admissions(events, marks, groups, table):
    require(groups and len(groups) == len(set(groups)), "Invalid selection")
    marked = [tuple(map(int, row.split())) for row in marks.splitlines()]
    require(all(len(r) == 5 for r in marked) and sorted(r[2] for r in marked) == sorted(groups),
            "Missing or duplicate admission")
    sizes = {group: count for group, count in table.values()}
    result = {}
    for field, step, g, pc, old in marked:
        calls = [e for e in events if e.group == g and e.step >= 1]
        require(calls and calls[0].source == "disc" and calls[0].step == step
                and calls[0].field <= field <= calls[0].end and pc == 0x28e550 and old == 0,
                "Unexpected first read")
        saved = calls[0].pages
        if saved:
            page, count, base = saved
            require(count == (sizes[g]+1)//2 and 0 <= page and page+count <= 691
                    and base == 0x2400000+(211+page)*4096, "Invalid saved program")
        result[g] = dict(first=step-1, pages=saved, later=[
            (e.step-1, e.source, bool(saved and e.pages == saved)) for e in calls[1:]])
    return result


def load_history(data, stop):
    """After measure validates paired cache records, include the update in each key."""
    history = []
    for at in range(0, len(data), 2*RECORD):
        row = struct.unpack_from(">10I", data, at)
        if row[3] == LOAD and row[1] < stop:
            hit = struct.unpack_from(">I", data, at+RECORD+32)[0]
            history.append(((row[2]-1, *row[4:7]), hit))
    return history


def hit_changes(a, b, focus):
    require(a and len(a) == len(b) and all(x[0] == y[0] for x, y in zip(a, b)),
            "Different data requests")
    delta = [(key, new) for (key, old), (_, new) in zip(a, b) if old != new]
    require(all(k[0] >= focus for k, _ in delta), "Cache results changed before trigger")
    return dict(requests=len(a), gained=[k for k, hit in delta if hit],
                lost=[k for k, hit in delta if not hit])


def compare(left, right, logs, files, table, groups, origin, focus, *, package_audit=None):
    require(5 <= focus < 4000, "Invalid focus")
    training = package_audit and origin in (8240, 35000, 3948, 23000, 30200)
    last = 4000 if training else 4100
    team, stage = ((18, 36, 38, 40), 3) if training else ((18, 36, 38, 2), 0)
    result = {"tiles": compare_tiles(left, right, last), "last": last}
    require(left("ram0.bin") == right("ram0.bin") and len(left("ram0.bin")) == 65536,
            "Different opening RAM")
    ram = left("ram0.bin")
    require(struct.unpack_from(">4H", ram, 0x40b0) == team and ram[0x4113] == stage,
            "Unexpected team or stage")
    a, b = left("ram.bin"), right("ram.bin")
    require(len(a) == len(b) == (last//100+1)*65536 and
            all(a[i:i+4096] == b[i:i+4096] for i in range(0x3000, len(a), 65536)),
            "Different fighter samples")
    for label, read, log in zip(("control", "trial"), (left, right), logs, strict=True):
        require(not read("store_bad.txt"), "Store failures")
        f, rows = step_records(read("step.tsv"), last)
        check_origin(rows[:4001], origin)
        keep, omitted = closed_programs(read("keep.tsv"), f[4000])
        def window(key):
            return keep if key == "keep.tsv" else read(key)
        *_, info = measure(window, last, report_edges=True)
        if package_audit:
            history = load_history(read("ranks.bin"), f[4000])
            if label == "control":
                original_loads = history
            else:
                result["cache"] = hit_changes(original_loads, history, focus)
        info["terminal_program_rows"] = omitted
        loader = read("ldchk.tsv")
        prefix = [line for line in loader.splitlines() if int(line.split()[0]) < f[0]]
        transfers = b"".join(line for line in loader.splitlines(keepends=True)
                             if int(line.split()[0]) < f[4000])
        if label == "trial" and package_audit:
            events, result["package"] = package_audit(read, keep, transfers, table, f, log)
        else:
            events = requests(keep, transfers, table)
        voices = effects(read, last, follow_starts=True)
        if label == "control":
            setup, baseline, original = prefix, events, voices
        else:
            require(prefix == setup, "Different selection loads")
            require([(e.step, e.group) for e in events] == [(e.step, e.group) for e in baseline],
                    "Different program requests")
            if not package_audit:
                result["admissions"] = admissions(events, read("first152.tsv"), groups, table)
            result["sources"] = [(x.step-1, x.group, x.source, y.source)
                                 for x, y in zip(baseline, events) if x.source != y.source]
            changes(original, voices)
            result["start_changes"] = [(x["clip"], x["occurrence"], x["delay"], y["delay"])
                                       for x, y in zip(original, voices)
                                       if (x["delay"] is None) != (y["delay"] is None)]
        with log.open(encoding="ascii") as stream:
            disk = drive(read, stream, files, last, 5, {})
        visible = read("visible.bin")
        info.update(holds=holds(visible, f, focus), commands=disk["commands"],
                    late_sum_followed=sum(e["delay"] for e in voices if (e["delay"] or 0) > 1),
                    by_type=disk["by_file_type"], meter=counters(visible, f[5], f[4000]),
                    first_music=music(read, f[0])-f[0],
                    underruns=underruns(read("snd.tsv"), f[0], f[last]),
                    unresolved=[(e["clip"], e["occurrence"]) for e in voices if e["delay"] is None],
                    delayed_starts=sum(e.get("started_at", 0) >= f[4000] for e in voices),
                    total_fields=f[4000]-f[0], through_tail=f[-1]-f[0],
                    focus_fields=f[focus+1]-f[focus],
                    eight_updates=f[min(4000, focus+8)]-f[focus],
                    before_focus=f[focus]-f[5], after_eight=f[4000]-f[min(4000, focus+8)],
                    focus_programs=[(e.group, e.source) for e in events if e.step == focus+1])
        result[label] = info
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--logs", nargs=2, type=Path, required=True)
    parser.add_argument("--groups", nargs="+", type=int, required=True)
    parser.add_argument("--origin", type=int, default=39600)
    parser.add_argument("--focus", type=int, default=3992)
    args = parser.parse_args()
    with args.iso.open("rb") as image:
        files = directory(image)
        (start, end), = [(a, b) for a, b, name in files if name == "OVL.BIN"]
        image.seek((start-150)*2048)
        table = programs(image.read((end-start)*2048))
    print(json.dumps(compare(lambda n: (args.control/n).read_bytes(),
                             lambda n: (args.trial/n).read_bytes(), args.logs, files, table,
                             args.groups, args.origin, args.focus), indent=2))
