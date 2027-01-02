"""Reconcile reported stream underruns with drive and loader completion fields."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path

from compare import require, step_records
from drive_overlap import commands, directory
from sparse_trial import underruns


def events(snd, begin, end):
    total = underruns(snd, begin, end)
    header, *rows = snd.splitlines()
    cols = [header.split().index(k) for k in (b"s6", b"s12", b"s13")]
    prior = None
    result = []
    for row in rows:
        values = row.split()
        field = int(values[0])
        if not begin <= field <= end:
            continue
        count, written, position = (int(values[i]) for i in cols)
        if prior is not None and count != prior:
            result.append(dict(field=field, delta=count-prior, written=written, position=position))
        prior = count
    require(sum(e["delta"] for e in result) == total, "Unaccounted underrun")
    return result


def window(event, reads, drive, files):
    """Bound a gap by adjacent verified loads. Do not guess when the drive match is ambiguous."""
    field = event["field"]
    before = [row for row in reads if row[0] < field]
    after = [row for row in reads if row[0] >= field]
    if not before or not after or before[-1][1] != after[0][1]:
        return dict(event, paired=False)
    prev, (done, name, offset, count) = before[-1][0], after[0]
    lo, = [a for a, b, n in files if n == name and a + offset + count <= b]
    matches = [(a, b) for a, b, label, key in drive if prev <= a <= b <= done and
               not label.startswith("cut_") and key == (lo+offset, count)]
    if len(matches) != 1:
        return dict(event, paired=False)
    start, stop = matches[0]
    intervening = [(a, b, label) for a, b, label, _ in drive if prev <= a < start]
    return dict(event, paired=True, previous_load=prev, next_load=done, file=name, offset=offset,
                start=start, stop=stop, completion_gap=done-prev, after_drive=done-stop,
                commands=Counter(kind for _, _, kind in intervening), timeline=intervening)


def report(read, log, files):
    fields, _ = step_records(read("step.tsv"), 4000)
    drive = list(commands(log, files, fields[0]-60))
    music = []
    for line in read("ldchk.tsv").splitlines():
        row = line.split()
        require(len(row) == 9 and row[7] == b"same", "Unchecked loader read")
        if row[3].startswith(b"MUS") and int(row[0]) >= fields[0]:
            music.append((int(row[0]), row[3].decode("ascii"), int(row[4]), int(row[5])))
    require(music and music == sorted(music, key=lambda row: row[0]), "Missing or unordered music")
    return [dict(window(event, music, drive, files), update=bisect_right(fields, event["field"])-1)
            for event in events(read("snd.tsv"), fields[0], fields[4000])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("drive", type=Path)
    args = parser.parse_args()
    with args.image.open("rb") as iso, args.drive.open() as stream:
        print(json.dumps(report(lambda f: (args.trial/f).read_bytes(), stream, directory(iso)), indent=2))
