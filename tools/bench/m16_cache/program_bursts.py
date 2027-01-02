"""Find same-update runs of consecutive program commands, keeping drive order."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import struct

from compare import require, step_records
from drive_overlap import commands, directory
from slot_pressure import directory as programs


def bursts(intervals, fields, base, groups):
    """Return complete multi-command runs. Intervening cuts or other files break a run."""
    current = []
    step = None
    for start, stop, label, (address, sectors) in intervals:
        index = bisect_right(fields, start) - 1
        program = (5 <= index < 4000 and stop < fields[4000]
                   and label in ("first_program", "repeat_program"))
        if not program or index != step:
            if len(current) >= 2:
                yield step, current
            current = []
        if program:
            offset = address - base
            require(offset in groups and groups[offset][1] == sectors, "Unknown program extent")
            group = groups[offset][0]
            current.append((group, offset, sectors, stop-start))
            step = index
    if len(current) >= 2:
        yield step, current


def report(read, log, iso, last):
    require(last in (4000, 4100), "Unexpected recording length")
    fields, _ = step_records(read("step.tsv"), last)
    files = directory(iso)
    (base, end), = [(a, b) for a, b, name in files if name == "OVL.BIN"]
    iso.seek((base - 150) * 2048)
    data = iso.read((end-base) * 2048)
    require(len(data) == (end-base) * 2048, "Short overlay file")
    groups = programs(data)
    result = []
    for step, run in bursts(commands(log, files, fields[5]), fields, base, groups):
        sizes = [struct.unpack_from(">H", data, 14 + 8 * group)[0] for group, *_ in run]
        result.append(dict(step=step, groups=[g for g, *_ in run], bytes=sizes,
                           sectors=[o for _, o, _, _ in run],
                           lengths=[n for _, _, n, _ in run],
                           durations=[d for *_, d in run]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("iso", type=Path)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    args = parser.parse_args()
    with args.iso.open("rb") as iso, args.log.open(encoding="ascii") as log:
        print(json.dumps(report(lambda f: (args.recording / f).read_bytes(), log, iso, args.last),
                         indent=2))
