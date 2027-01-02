"""Validate the private SH-2 read adapter on the unmodified Trial 4 file layout."""
import struct

from compare import RECORD, require, step_records
from delivery_plan import intervals
from evictions import entries

# Last 42 sectors are a temporary view immediately following the stage.
# All three are checked independently against the expected cold contents.
SLICES = ((880, 16, b"751cfb61fae1b87b"), (896, 35, b"cef6953f4b5e17e2"),
          (931, 7, b"1f9796e1f83af22b"))


def results(raw, start, stop):
    rows = [r for line in raw.splitlines() if start <= int((r := line.split())[0]) <= stop]
    parts = []
    for row in rows:
        require(len(row) == 9 and row[1:4] == [b"S", b"read", b"ROMG.BIN"]
                and row[7] == b"same" and int(row[6]) == 2048*int(row[5]), "Other or short transfer")
        parts.append((int(row[4]), int(row[5]), row[8]))
    require(tuple(parts) == SLICES, "Wrong delivery order or bytes")
    fields = [int(row[0]) for row in rows]
    require(fields == sorted(fields), "Unordered delivery")
    return fields


def retired(raw, start, stop):
    """Bracket the slave call with recorded cache-directory snapshots."""
    require(len(raw) % (2*RECORD) == 0, "Truncated directory")
    rows = [(struct.unpack_from(">I", raw, i+4)[0], i) for i in range(0, len(raw), RECORD)]
    before = max(i for field, i in rows if field == start)
    after = min(i for field, i in rows if field == stop)
    require(after == before+RECORD, "Other directory activity during stage load")
    old, new = entries(raw, before), entries(raw, after)
    removed = set(intervals(old, 220160))
    require(removed and new == {k: span for k, span in old.items() if k not in removed},
            "Incorrect tag retirement")
    return len(removed)


def window(read):
    fields, _ = step_records(read("step.tsv"), 4000)
    start, stop, end_sector, sequence, top = map(int, read("delivery110.tsv").split())
    require(fields[0] <= start < stop < fields[1] and end_sector == 938
            and sequence == 0x3f1226 and top == 274432, "Invalid handoff")
    times = results(read("ldchk.tsv"), start, stop)
    return start, stop, times


def report(read, drive):
    start, stop, times = window(read)
    fields, _ = step_records(read("step.tsv"), 4000)
    records = [row.split() for row in drive]
    require(records and all(len(r) == 17 for r in records), "Invalid drive log")
    index, = [i for i, row in enumerate(records) if int(row[5]) == 36901+880
              and fields[0] <= int(row[0]) <= times[0]]
    cmd = records[index]
    require(index+1 < len(records) and cmd[15] == "cut" and int(cmd[6]) == 150
            and start <= int(cmd[0]) <= start+1 and times[-1] <= int(cmd[14]) <= stop+1,
            "Unexpected read-ahead")
    # The following seek reports where the drive stopped, not the loader's
    # logical file position. Verification runs while read-ahead is active.
    following = records[index+1]
    advanced = int(following[4])-int(cmd[5])
    require(following[3] == "seek" and int(following[0]) >= int(cmd[14])
            and 58 <= advanced <= 150, "Unexpected final drive position")
    return dict(start=start, seek=int(cmd[0]), reads=times, returned=stop,
                drive_end=int(cmd[14]), extra_sectors=advanced-58,
                retired=retired(read("ranks.bin"), start, stop),
                read_fields=times[-1]-times[0], verification_fields=stop-times[-1],
                through_step_one=fields[1]-fields[0])


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("drive", type=Path)
    args = parser.parse_args()
    with args.drive.open() as stream:
        print(json.dumps(report(lambda name: (args.trial/name).read_bytes(), stream), indent=2))
