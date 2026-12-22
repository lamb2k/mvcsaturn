"""Validate the first fatal and one stopped-field sample from a ladder replay."""
from pathlib import Path
import struct

from ladder_controls import report as controls
from ladder_progress import report as progress


def decode(lines, last):
    if len(lines) != 2:
        raise ValueError("need both fatal samples")
    rows = []
    for line in lines:
        values = [int(s, 16) for s in line.split()]
        if len(values) != 35 or any(x < 0 or x > 0xffffffff for x in values):
            raise ValueError("invalid sample")
        field, master, master_pr, slave, slave_pr, *debug = values
        if debug[0] != 0x4d564353 or not debug[6] or field <= last:
            raise ValueError("invalid fatal or sample field")
        rows.append(dict(field=field, master=master, master_pr=master_pr,
                         slave=slave, slave_pr=slave_pr, code=debug[6],
                         detail=debug[7], exc_pc=debug[8], exc_pr=debug[9]))
    first, stopped = rows
    if stopped["field"] != first["field"] + 1 or first["code"] != stopped["code"]:
        raise ValueError("unstable fatal")
    return dict(first=first, stopped=stopped,
                detail_changed=first["detail"] != stopped["detail"])


def match(reference, replay):
    """Compare closed captures. Caller must separately pin disc and runner inputs."""
    if reference.resolve() == replay.resolve():
        raise ValueError("need a separate replay")
    for d in (reference, replay):
        if progress(d)["exit"] != 1:
            raise ValueError("unexpected ladder exit")
        if (d.parent / (d.name + ".stderr.log")).read_bytes().splitlines()[-1:] != [b"guest fatal"]:
            raise ValueError("missing guest fatal")
    files = ["progress.tsv", "pads.bin", "ladder.tsv", "state.txt", "watch.txt", "route.txt"]
    wins = progress(reference)["win_fields"]
    for field in wins:
        files.extend([f"clear_{field}.rgba", f"clear_{field}.txt"])
    for d in (reference, replay):
        if {p.name for p in d.glob("clear_*")} != set(files[6:]):
            raise ValueError("win capture list differs")
    for name in files:
        data = (reference / name).read_bytes()
        if not data or data != (replay / name).read_bytes():
            raise ValueError("empty or differing " + name)
    checked = controls(replay)
    field, gf, pad = struct.unpack("<III", (replay / "pads.bin").read_bytes()[-12:])
    if not checked["closed"] or checked["through_field"] != field:
        raise ValueError("incomplete controller audit")
    samples = decode((replay / "fatal.tsv").read_text().splitlines(), field)
    return dict(matched=len(files), checked=checked["checked"], last=[field, gf, pad],
                **samples)


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("replay", type=Path)
    args = parser.parse_args()
    print(json.dumps(match(args.reference, args.replay)))
