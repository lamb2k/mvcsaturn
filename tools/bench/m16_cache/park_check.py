"""Audit the post-music M16 CD partition probe against the original recording."""
import argparse
from collections import Counter
import json
from pathlib import Path

from compare import compare, require, step_records


def music(read, first):
    lines = read("snd.tsv").splitlines()
    names = lines[0].split()
    col = names.index(b"s21")
    rows = [p for line in lines[1:] if int((p := line.split())[0]) >= first]
    require(rows and int(rows[0][col]) == 0, "No initial music state")
    for row in rows:
        if int(row[col]):
            require(int(row[col]) == 1, "Missing first key-on")
            return int(row[0])
    raise ValueError("No music start")


def audit(log, sectors, disk, start):
    """Require one ordered source per request, including warm-up and repeats."""
    require(sectors and len(set(sectors)) == len(sectors), "Invalid sector list")
    lines = log.splitlines()
    require(lines and lines[0].split()[1:] == [b"1", b"init", b"1"], "Probe not enabled")
    previous = int(lines[0].split()[0])
    i = 0
    pending = None
    copied = []
    ready = False
    for line in lines[1:]:
        parts = line.split()
        require(len(parts) in (4, 5), "Malformed event")
        field, step, op, sector = int(parts[0]), int(parts[1]), parts[2], int(parts[3])
        require(field >= previous and step >= 1 and sector >= 3840 and sector % 4 == 0,
                "Bad time or sector")
        previous = field
        if op == b"copy":
            require(len(parts) == 4 and pending is not None and sector == pending[1],
                    "Unexpected buffer copy")
            copied.append((pending[0], field, sector))
            pending = None
            continue
        require(len(parts) == 5 and pending is None and op in (b"ask", b"defer"), "Bad dispatch")
        if op == b"defer":
            require(not ready and field <= start, "Late deferral")
        else:
            require(field >= start - 1, "Early dispatch")
            ready = True
        index = sectors.index(sector) if ready and sector in sectors else -1
        require(index == int(parts[4]), "Incorrect partition offset")
        if index == -1:
            require(i < len(disk) and disk[i][1] == sector and disk[i][0] >= field,
                    "Missing disc completion")
            previous = disk[i][0]
            i += 1
        else:
            pending = (field, sector)
    require(pending is None and i == len(disk) and copied, "Incomplete dispatch history")
    return copied


def report(before, after, last, sectors):
    fields, _ = step_records(after("step.tsv"), last)
    first = fields[0]
    require(before("ram0.bin") == after("ram0.bin"), "Different initial RAM")
    start = music(after, first)
    require(start == music(before, first), "Music start changed")
    for name, column in [("step.tsv", 1), ("answers.tsv", 0), ("ldchk.tsv", 0),
                         ("snd.tsv", 0), ("voices.tsv", 1)]:
        def prefix(read):
            return [line for line in read(name).splitlines()
                    if not (v := line.split()[column]).isdigit() or int(v) <= start]
        require(prefix(before) == prefix(after), "Opening changed in " + name)
    disk = []
    for line in after("ldchk.tsv").splitlines():
        p = line.split()
        require(len(p) >= 8 and p[7] == b"same", "Unverified loader data")
        if p[3] == b"ROMD.BIN" and int(p[0]) >= first and int(p[4]) >= 3840:
            require(p[5:7] == [b"4", b"8192"], "Wrong transfer length")
            disk.append((int(p[0]), int(p[4])))
    copies = audit(after("park60.tsv"), sectors, disk, start)
    require(copies[0][0] > start, "Transfer during opening")
    result = compare(before, after, last)
    timed = [(a, b, k) for a, b, k in copies if fields[5] <= a < fields[4000]]
    return dict(music=start, full_copies=len(copies), measured=len(timed),
                durations=Counter(b - a for a, b, k in timed),
                after_1500=sum(a >= fields[1500] for a, b, k in timed), comparison=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("sectors", help="Comma separated sectors in partition order")
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda f: (args.baseline / f).read_bytes(),
                            lambda f: (args.trial / f).read_bytes(), args.last,
                            list(map(int, args.sectors.split(",")))), indent=2))
