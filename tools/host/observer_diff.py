"""Compare two MAME tap captures of the same scripted scene, with one observer changed."""
import argparse
from itertools import zip_longest
from pathlib import Path
import sys


def read(path, width):
    previous = 0
    with path.open(encoding="ascii") as src:
        for line in src:
            frame, *words = line.split()
            row = (int(frame), *(int(v, 16) for v in words))
            if len(row) != width or row[0] < previous or min(row) < 0:
                raise ValueError(f"invalid record in {path}")
            previous = row[0]
            yield row


def capture(folder, frames):
    snapshots = list(read(folder / "frames.tsv", 9))
    if [r[0] for r in snapshots] != list(range(1, frames+1)):
        raise ValueError("incomplete frame sequence")
    writes = list(read(folder / "stores.tsv", 5))
    bus = list(read(folder / "bus.tsv", 6))
    if not writes or not bus or any(r[1] not in (1, 2) or not 1 <= r[0] <= frames for r in bus):
        raise ValueError("empty or invalid bus or stores")
    if writes != [(r[0], *r[2:]) for r in bus if r[1] == 1]:
        raise ValueError("store log disagrees with bus")
    if len(bus) == len(writes):
        raise ValueError("no watched reads")
    return snapshots, writes, bus


def compare(control, probe, frames):
    for name in ("frames.tsv", "stores.tsv", "bus.tsv"):
        if (control / name).samefile(probe / name):
            raise ValueError(f"shared input {name}")
    a, b = capture(control, frames), capture(probe, frames)
    counts = []
    for label, left, right in zip(("frames", "writes", "bus"), a, b):
        counts.append(f"{label}={len(left)}/{len(right)}")
        for i, (x, y) in enumerate(zip_longest(left, right)):
            if x != y:
                raise ValueError(f"{' '.join(counts)} first difference at {label}[{i}] {x} vs {y}")
    return " ".join(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("control", type=Path)
    p.add_argument("probe", type=Path)
    p.add_argument("--frames", type=int, required=True)
    args = p.parse_args()
    try:
        print(compare(args.control, args.probe, args.frames))
    except (OSError, ValueError) as exc:
        sys.exit(f"FAIL {exc}")
