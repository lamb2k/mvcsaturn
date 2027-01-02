"""Check the final roster's planned sound transfers on the slow Trial 4 probe."""
from bisect import bisect_right

from compare import require, step_records
from park_check import music
from partner_preload import loader_sum
from sound_plan import metadata, plan


COMMON = ((72, 2), (74, 2), (76, 2))
FIGHTER = ((0, 8), (8, 8), (16, 7))
CARRY = ((0, 2), (2, 8), (10, 8), (18, 5))


def sources(get, *, carry=False):
    """Recreate the unchanged prefixes and sound RAM addresses from the input disc."""
    meta = metadata(get("SNDTAB.BIN"))
    chosen, layout = plan(meta, [18, 36, 38, 40])
    require(list(layout["prefixes"].items()) == [(0, 158384), (9, 45286)] and
            layout["ring_base"] == 207872, "Different sound plan")
    expected = []
    addresses = {}
    base = 32
    for bank, spans in ((0, COMMON), (9, CARRY if carry else FIGHTER)):
        name = f"SND{2*bank:02}.BIN"
        data = get(name)
        for pos, count in spans:
            chunk = data[pos*2048:(pos+count)*2048]
            require(len(chunk) == count*2048, "Short sound bank")
            expected.append((name.encode(), pos, count, loader_sum(chunk).lstrip(b"0") or b"0"))
        for clip in chosen:
            file, offset, size, _ = meta[0][clip]
            if file == bank:
                require(offset+size <= layout["prefixes"][bank], "Uncovered planned clip")
                addresses[clip] = base+offset
        base += layout["prefixes"][bank]
    require(len(addresses) == len(chosen) == 33, "Missing planned clip")
    return expected, addresses


def service(raw, loader, first, key_on, expected, *, carry=False, early_eight=False):
    require(not early_eight or carry, "Early service needs the carry setup")
    short_first = carry and not early_eight
    calls = [tuple(map(int, line.split())) for line in raw.splitlines()]
    require(len(calls) == len(expected)+1 == (8 if short_first else 7) and all(len(c) == 5 for c in calls),
            "Missing plan calls")
    if carry:
        require(calls[3][0] == first and [c[1] for c in calls] == [0]*4+[1]*(len(calls)-4),
                "Wrong early prefix timing")
    else:
        require(calls[0][1] == 0 and calls[0][0] < first < calls[1][0], "Wrong plan window")
    require(calls[-1][0] <= key_on, "Wrong plan window")
    for i, (field, step, index, old, new) in enumerate(calls):
        require((old, new) == (2, 8 if 3+int(short_first) <= i < len(expected) else 2) and
                index == (0 if i < 3 else 1 if i < len(expected) else 2), "Wrong plan limit")
        if i:
            require(field > calls[i-1][0] and step >= max(0 if carry else 1, calls[i-1][1]),
                    "Plan call order")
    rows = []
    for line in loader.splitlines():
        row = line.split()
        require(len(row) == 9, "Malformed loader result")
        field = int(row[0])
        if calls[0][0] <= field <= calls[-1][0] and row[3] in (b"SND00.BIN", b"SND18.BIN"):
            pos, count = map(int, row[4:6])
            # Demand requests outside the planned ranges may interleave.
            if (row[3] == b"SND00.BIN" and pos < 78 and pos+count > 72 or
                    row[3] == b"SND18.BIN" and pos < 23):
                require(row[1:3] == [b"S", b"read"] and row[7] == b"same" and
                        int(row[6]) == 2048*count, "Unverified plan response")
                rows.append((field, (row[3], pos, count, row[8])))
    require([r[1] for r in rows] == expected, "Different planned bytes")
    for i, (field, _) in enumerate(rows):
        require(calls[i][0] <= field <= calls[i+1][0], "Delivery outside service")
    return dict(begin=calls[3][0], delivered=[r[0] for r in rows], acknowledged=calls[-1][0])


def check(read, source, drive, *, carry=False, early_eight=False):
    fields, _ = step_records(read("step.tsv"), 4000)
    key_on = music(read, fields[0])
    expected, addresses = source
    result = service(read("plan217.tsv"), read("ldchk.tsv"), fields[0], key_on, expected,
                     carry=carry, early_eight=early_eight)
    commands = [row for line in drive
                if result["begin"] <= int((row := line.split())[0]) <= result["acknowledged"]]
    if carry:
        cmds = [row for row in commands if 14069 <= int(row[5]) < 14155]
        sequence = ([(14069, 86, "cut"), (14077, 78, "cut"), (14085, 7, "done")] if early_eight else
                    [(14069, 2, "done"), (14071, 84, "cut"), (14079, 76, "cut"), (14087, 5, "done")])
        require([(int(c[5]), int(c[6]), c[15]) for c in cmds] == sequence,
                "Different interrupted prefix")
        for cmd, field in zip(cmds, result["delivered"][3:], strict=True):
            require(int(cmd[0]) <= field <= int(cmd[14])+1, "Unmatched sound delivery")
        result["prefix_commands"] = len(cmds)
    else:
        require(len(commands) == 1 and len(commands[0]) == 17, "Unexpected prefix commands")
        cmd = commands[0]
        require(int(cmd[0]) == result["begin"] and cmd[3] == "seek" and
                tuple(map(int, cmd[5:7])) == (14069, 86) and cmd[15] == "cut" and
                result["acknowledged"] <= int(cmd[14]) < key_on, "Different fighter read-ahead")
    starts = 0
    for line in read("voices.tsv").splitlines():
        row = line.split()
        if row[0] == b"K" and fields[5] <= int(row[1]) < fields[-1] and int(row[4]) in addresses:
            require(int(row[8]) == addresses[int(row[4])], "Displaced planned sound")
            starts += 1
    require(starts, "No planned starts")
    timing = dict(last_drive_end=int(cmd[14])) if carry else dict(drive_cut=int(cmd[14]))
    return dict(**result, **timing, planned_starts=starts, music_field=key_on,
                music_update=bisect_right(fields, key_on)-1)
