"""Validate the private SH-2 read adapter on the unmodified Trial 4 file layout."""
import struct

from compare import RECORD, require, step_records
from delivery_plan import intervals
from evictions import entries

# Last 42 sectors are a temporary view immediately following the stage.
# All three are checked independently against the expected cold contents.
SLICES = ((880, 16, b"751cfb61fae1b87b"), (896, 35, b"cef6953f4b5e17e2"),
          (931, 7, b"1f9796e1f83af22b"))
# The recorder prints hexadecimal values without leading zeroes.
RECURRING = (SLICES[0], (896, 35, b"4539964703c4e17f"), (931, 7, b"8e028da3477065a"))
FOLLOW = (SLICES[0], (896, 35, b"52cb1468fa2e7e4d"), (931, 7, b"cac957a4372ab340"))
WORKING_SET = (SLICES[0], (896, 35, b"1b2306a640568230"), (931, 7, b"ba4a60d3a01ce1b2"))
BORROW = (SLICES[0], (896, 35, b"f8f817409cc2f77a"), WORKING_SET[2])
COMBINED = ((880, 16, b"94942545bea8f603"), (896, 35, b"c50f4883b2b91ec7"),
            (931, 7, b"954b2b87d1539094"))
PREDICTED = ((880, 16, b"8522eff5a03ecd39"), (896, 35, b"560513bb46dbb39a"),
             (931, 7, b"b83b6c26f6ea2695"))
TARGETED = ((880, 16, b"1a56a5cdd11c58c6"), (896, 35, b"a0a0e7ce1d840e1a"),
            (931, 7, b"e329915edcd7a383"))
PREDICTIONS = {
    "predicted": PREDICTED,
    "targeted": TARGETED,
    "filter_only": (PREDICTED[0], (896, 35, b"90804cd09e762b1c"), TARGETED[2]),
    "opening_run": ((880, 16, b"cadb5a22e73122ca"), (896, 35, b"abfa93a80255ee6a"), TARGETED[2]),
}
PREDICTIONS["stage_effects"] = (*PREDICTIONS["opening_run"][:2], (931, 7, b"c47354e37c50f526"))
PREDICTIONS["stage_pin"] = (*PREDICTIONS["opening_run"][:2], (931, 7, b"d89beca2f4e177c8"))
PREDICTIONS["stage_tiles"] = (PREDICTIONS["stage_pin"][0], (896, 35, b"393a6739b2837b30"),
                              (931, 7, b"cc18486052612234"))
LAYOUTS = {"base": SLICES, "recurring": RECURRING, "follow": FOLLOW, "working": WORKING_SET,
           "borrow": BORROW, "combined": COMBINED, **PREDICTIONS}


def results(raw, start, stop, *, layout="base"):
    rows = [r for line in raw.splitlines() if start <= int((r := line.split())[0]) <= stop]
    parts = []
    for row in rows:
        require(len(row) == 9 and row[1:4] == [b"S", b"read", b"ROMG.BIN"]
                and row[7] == b"same" and int(row[6]) == 2048*int(row[5]), "Other or short transfer")
        parts.append((int(row[4]), int(row[5]), row[8]))
    if layout is None:
        require(tuple(parts) in LAYOUTS.values(), "Unknown delivery layout")
    else:
        require(tuple(parts) == LAYOUTS.get(layout), "Wrong delivery order or bytes")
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


def window(read, *, layout="base"):
    fields, _ = step_records(read("step.tsv"), 4000)
    start, stop, end_sector, sequence, top = map(int, read("delivery110.tsv").split())
    require(fields[0] <= start < stop < fields[1] and end_sector == 938
            and sequence == 0x3f1226 and top == 274432, "Invalid handoff")
    times = results(read("ldchk.tsv"), start, stop, layout=layout)
    return start, stop, times


def opening_transfer(read, records, close, fields, extended=False, unused=False, *, later=False):
    """Check opening_read.c through the first key-on of each requested effect."""
    require(not unused or extended, "Only the extended plan loads 611")
    require(not later or (extended and not unused), "Conflicting 611 checks")
    trace = "opening117.tsv" if extended else "opening113.tsv"
    start, end, step, cursor, *addresses = map(int, read(trace).split())
    target = [207872, 212188, 217176] if extended else [207872, 212188]
    require(close == start < end < fields[1] and step == 1 and addresses == target
            and cursor == (14668 if extended else 9304), "Invalid opening handoff")
    rows = [r for line in read("ldchk.tsv").splitlines()
            if start < int((r := line.split())[0]) <= end]
    parts = [(b"2", b"5", b"10240")]
    if extended:
        parts.append((b"7", b"7", b"14336"))
    require(len(rows) == len(parts), "Wrong number of opening reads")
    loaded = start
    for row, part in zip(rows, parts):
        require(len(row) == 9 and row[1:8] == [b"S", b"read", b"SND06.BIN", *part, b"same"]
                and loaded <= int(row[0]), "Wrong opening read")
        loaded = int(row[0])
    commands = [r for r in records if start <= int(r[0]) < loaded]
    require(len(commands) == len(parts), "Wrong number of opening commands")
    for command, (sector, count, _) in zip(commands, parts):
        require(command[3] == ("seek" if sector == b"2" else "next") and
                int(command[5]) == 13784 + int(sector) and int(command[6]) == int(count)
                and command[15] == "done" and start < int(command[14]) <= end,
                "Wrong opening drive command")
    expected = [b"0:481:207872:4316", b"1:422:212188:4988"]
    if extended:
        expected.append(b"2:611:217176:5364")
    waiting = {481: addresses[0], 422: addresses[1]}
    if extended and not (unused or later):
        waiting[611] = addresses[2]
    first_later = None
    starts = {}
    snapshot = False
    pending = None
    for line in read("voices.tsv").splitlines():
        row = line.split()
        require(row and row[0] in (b"Q", b"K", b"C"), "Unknown voice record")
        if row[0] == b"C":
            if int(row[1]) == end+1:
                require(not snapshot and list(map(int, row[2:6])) == [1, 207872, 218112, cursor]
                        and row[16:] == expected, "Incorrect opening cache contents")
                snapshot = True
            continue
        f, _, ptr, clip, due, born, now, address = map(int, row[1:9])
        require(not unused or clip != 611, "Unexpected request for 611")
        if later and clip == 611 and first_later is None:
            require(row[0] == b"Q" and fields[600] <= f < fields[4000],
                    "Expected 611 only after the opening")
            first_later = f
        if clip in waiting:
            limit = 600 if clip == 611 else 120
            require(fields[5] <= f < fields[limit] and address == waiting[clip] and now == due,
                    "Late or displaced opening sound")
            key = (ptr, clip, due, born)
            if row[0] == b"Q":
                require(pending is None, "Repeated opening check")
                pending = key, f
            else:
                require(pending and pending[0] == key and pending[1] <= f,
                        "Unpaired opening key-on")
                pending = None
                starts[clip] = f
                del waiting[clip]
    require(snapshot and not waiting, "Missing opening snapshot or key-on")
    if later:
        require(first_later is not None, "No later request for 611")
        # A later request may miss or start from a replacement allocation.
        # Give no credit for a preload start. Audit playback separately.
        return dict(close=start, loaded=loaded, returned=end, starts=starts,
                    first_later_check=first_later)
    return dict(close=start, loaded=loaded, returned=end, starts=starts)


def report(read, drive, *, opening=False, extended=False, unused=False, layout="base", later=False,
           six=None, pin_pair=False, carry=False):
    require(not pin_pair or (six is not None and layout == "combined"), "Different pin experiment")
    require(not unused or extended, "Unused effect check requires extended plan")
    require(not later or (extended and not unused), "Later check requires extended plan")
    require(layout in LAYOUTS and (layout == "base" or not (opening or extended)), "Different experiment")
    start, stop, times = window(read, layout=layout)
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
    # The first cache snapshot after the stage call is taken when the
    # final close returns, including any opening transfer at that site.
    sound = (opening_transfer(read, records, stop, fields, extended, unused, later=later)
             if opening or extended else None)
    if layout in ("stage_effects", "stage_pin", "stage_tiles"):
        from stage_effects import transfer as stage_effects
        sound = stage_effects(read, records, stop, fields, pinned=layout != "stage_effects")
        if layout == "stage_tiles":
            from opening_tiles import verify_calls
            sound["tile_calls"] = verify_calls(read)
    if six is not None:
        from match_sound import transfer
        require(sound is None and layout in ("base", "working", "borrow", "combined"),
                "Conflicting opening plans")
        sound = transfer(read, records, stop, fields, six, pin_pair=pin_pair)
    snapshot = sound["returned"] if sound else stop
    prior = start
    if layout in PREDICTIONS:
        # Partner 2 has no cache call at the read site. The final preceding
        # return and first post-load call must still be adjacent records.
        prior = 7121
        require((start, stop) == (7148, 7197) and not any(
            row[3] == b"ROMD.BIN" and prior < int(row[0]) <= stop
            for row in map(bytes.split, read("ldchk.tsv").splitlines())), "Interrupted prediction")
    if carry:
        # The prefix and a program now run before the next ROMD call.
        # The adjacent snapshots still have to prove exact tag retirement.
        require(pin_pair and six is not None, "Carry requires protected sound")
        raw = read("ranks.bin")
        snapshot = next((struct.unpack_from(">I", raw, i+4)[0] for i in range(0, len(raw), RECORD)
                         if struct.unpack_from(">I", raw, i+4)[0] > start), None)
        require(snapshot is not None and sound["returned"] < snapshot <= fields[5] and
                not any(a[3] == b"ROMD.BIN" and start < int(a[0]) <= snapshot
                        for a in map(bytes.split, read("ldchk.tsv").splitlines())),
                "Missing or interrupted carry snapshot")
    result = dict(start=start, seek=int(cmd[0]), reads=times, returned=stop,
                  drive_end=int(cmd[14]), extra_sectors=advanced-58,
                  retired=retired(read("ranks.bin"), prior, snapshot),
                  read_fields=times[-1]-times[0], verification_fields=stop-times[-1],
                  through_step_one=fields[1]-fields[0])
    if sound:
        result["opening"] = sound
    if carry:
        result["retirement_observed"] = snapshot
    return result


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("drive", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--opening", action="store_true", help="verify the two-effect preload")
    mode.add_argument("--extended", action="store_true", help="verify the three-effect preload")
    mode.add_argument("--layout", choices=sorted(LAYOUTS), default="base")
    parser.add_argument("--unused-611", action="store_true", help="require no requests for 611 on 23000")
    args = parser.parse_args()
    with args.drive.open() as stream:
        print(json.dumps(report(lambda name: (args.trial/name).read_bytes(), stream,
                                opening=args.opening, extended=args.extended,
                                unused=args.unused_611, layout=args.layout), indent=2))
