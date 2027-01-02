"""Find one bounded opening read for a matched set of Trial 4 fights."""
import argparse
import json
from pathlib import Path
import struct

from compare import require
from effect_delays import effects
from sound_plan import from_image, plan


def cold(events, count, planned, until):
    first = {}
    for event in events:
        k = event["clip"]
        require(0 <= k < count, "Unknown clip")
        if event["update"] < until:
            first.setdefault(k, event)
    return {k: e for k, e in first.items() if k not in planned and not e["ready"]}


def select(clips, histories, sectors=10):
    """Maximize distinct shared cold starts, then minimize transfer and sample bytes."""
    require(len(histories) >= 2 and 1 <= sectors <= 10, "Invalid training set or buffer")
    shared = set.intersection(*(set(row) for row in histories))
    require(all(0 <= k < len(clips) for k in shared), "Unknown clip")
    spans = {}
    for k in shared:
        bank, offset, size, _ = clips[k]
        spans[k] = bank, offset // 2048, (offset + size + 2047) // 2048
    choices = []
    for bank, start, _ in spans.values():
        ids = sorted(k for k, (b, lo, hi) in spans.items()
                     if b == bank and start <= lo and hi <= start + sectors)
        if ids:
            length = max(spans[k][2] for k in ids) - start
            size = sum(clips[k][2] for k in ids)
            choices.append((-len(ids), length, size, bank, start, ids))
    if not choices:
        return None
    _, length, size, bank, start, ids = min(choices)
    return dict(file=f"SND{2*bank:02}.BIN", sector=start, sectors=length,
                sample_bytes=size, clips=ids)


def report(meta, training, tests, until=120):
    require(5 < until <= 4000 and tests, "Invalid opening or missing test")
    paths = [Path(path).resolve() for path, _ in training + tests]
    require(len(set(paths)) == len(paths), "Repeated recording")
    ram = (paths[0] / "ram0.bin").read_bytes()
    require(len(ram) == 65536, "Invalid opening RAM")
    roster = struct.unpack_from(">4H", ram, 0x40b0)
    planned, _ = plan(meta, roster)
    clips = meta[0]

    def read_run(item):
        path, last = item
        require(int(last) in (4000, 4100), "Unexpected recording length")
        def read(name):
            return (Path(path) / name).read_bytes()
        require(read("ram0.bin") == ram, "Different opening RAM")
        return cold(effects(read, int(last)), len(clips), planned, until)

    rows = list(map(read_run, training))
    choice = select(clips, rows)
    ids = choice["clips"] if choice else []
    checks = []
    for item in tests:
        row = read_run(item)
        checks.append(dict(cold=sorted(row), covered=[
            dict(clip=k, update=row[k]["update"], delay=row[k]["delay"])
            for k in ids if k in row]))
    return dict(roster=roster, before_update=until, shared=sorted(set.intersection(
        *(set(row) for row in rows))), candidate=choice, checks=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    for flag in ("--train", "--test"):
        parser.add_argument(flag, action="append", nargs=2, metavar=("DIR", "LAST"), required=True)
    parser.add_argument("--until", type=int, default=120)
    args = parser.parse_args()
    print(json.dumps(report(from_image(args.image), args.train, args.test, args.until), indent=2))
