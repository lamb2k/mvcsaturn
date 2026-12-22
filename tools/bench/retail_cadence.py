"""Read-only comparison of capref captures and optional MvC timed.tsv files."""
import argparse
from collections import Counter
import itertools
import json
from pathlib import Path

from PIL import Image


def report(frames):
    runs = []
    windows = []
    fields = changes = 0
    for _, group in itertools.groupby(frames):
        length = sum(1 for _ in group)
        if fields:
            changes += 1
        while len(windows) <= (fields + length - 1) // 60:
            windows.append(0)
        if fields:
            windows[fields // 60] += 1
        fields += length
        runs.append(length)
    if fields < 60:
        raise ValueError("need at least 60 fields")
    windows = windows[:fields // 60]
    return dict(fields=fields, changes=changes, per60=round(60*changes/fields, 3),
                windows=Counter(windows), runs=Counter(runs), longest=max(runs),
                over_two=sum(r > 2 for r in runs))


def images(folder, prefix, start, count):
    paths = sorted(folder.glob(prefix + "*.png"))
    if [int(p.stem[len(prefix):]) for p in paths[:count]] != list(range(start, start+count)):
        raise ValueError(f"missing or displaced capture in {folder}")
    for path in paths[:count]:
        with Image.open(path) as im:
            yield im.size, im.convert("RGB").tobytes()


def pads(root):
    events = {}
    for line in (root/"pr/mame_busy1.tsv").read_text().splitlines():
        frame, key, value = line.split("\t")
        events.setdefault(int(frame), []).append((key, int(value)))
    held = set()
    arcade = []
    for i in range(3500):
        for key, value in events.get(i, []):
            (held.add if value else held.discard)(key)
        if i >= 1700:
            arcade.append(held.copy())
    mismatches = []
    pos = 0
    for end, one, two, duration in json.loads((root/"imgs/busy1/inputs.json").read_text()):
        keys = set()
        for port, pad in enumerate((one, two), 1):
            for key in pad:
                if key in "XYZABC":
                    key = f"Button {'XYZABC'.index(key)+1}"
                keys.add(f"P{port} {key}")
        if end != pos + duration or duration <= 0:
            raise ValueError("discontinuous input script")
        mismatches.extend(i for i in range(pos, end) if keys != arcade[i])
        pos = end
    if pos != len(arcade):
        raise ValueError("unequal input durations")
    return dict(matched=pos-len(mismatches), prefix=mismatches[0] if mismatches else pos)


def timed(path):
    with path.open() as stream:
        names = next(stream).split()
        rows = [dict(zip(names, line.split())) for line in stream][-1800:]
    start = int(rows[0]["field"])
    if [int(r["field"]) for r in rows] != list(range(start, start+1800)):
        raise ValueError("need 1800 consecutive fields")
    return report(row["pixels"] for row in rows)


def intervals(values):
    ticks = [i for i in range(1, len(values)) if values[i] != values[i-1]]
    return [b-a for a, b in zip(ticks, ticks[1:])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capref", type=Path)
    parser.add_argument("traces", nargs="*", type=Path)
    args = parser.parse_args()
    root = args.capref
    out = {"scripts": pads(root)}
    for label, path, prefix, start, length in [
        ("saturn", "imgs/busy1", "b", 2, 1800),
        ("arcade", "mame/snap/busy1", "f", 1700, 1800),
        ("busy2", "imgs/busy2", "b", 6814, 1500),
        ("solo2", "imgs/solo2", "s", 1, 1000),
    ]:
        folder = root/path
        out[label] = report(images(folder, prefix, start, length))
        if label in ("busy2", "solo2"):
            with (folder/"frames.jsonl").open() as stream:
                timer = [json.loads(s)["timer"] for s in stream]
            if len(timer) != length:
                raise ValueError("timer and image lengths differ")
            out[label]["timer"] = intervals(timer)
        elif label == "arcade":
            out[label]["timer"] = intervals([
                (folder/f"ram_{i:05d}.bin").read_bytes()[0x7d83]
                for i in range(start, start+length)])
    for trace in args.traces:
        out[str(trace)] = timed(trace)
    print(json.dumps(out, indent=2))
