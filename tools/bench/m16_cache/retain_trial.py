"""Compare the 5412 padding probe with stock or an installation-only control."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

from action_preload import block_sum, requirements, screen
from action_trial import digest
from burst_retention import compare, load_history
from clusters import PACKED_PUT
from compare import LOAD, PUT, RECORD, requests, require, step_records
from drive_overlap import commands, directory
from opening_programs import requests as program_requests
from park_check import music
from retain_padding import ORIGINS, SOURCE, TAIL, build, carrier, sample, select, verify
from retain_sector import check_answers
from slot_pressure import directory as programs

CODE = "f12eb7c02bb6733a95cf0f68bf154a3b7b8b92dbc69442027a2406521edbd864"
BLOCK = "5183ef4b207e92e79ff8daebc870b8b78cf6091e50aab33f044705e154b34b90"
DIRECT_CODE = "3a604b0ffc36b70f31ee26f5b26c6de86d5de140156235ec3a5dc783523f8f10"
DIRECT_BLOCK = "be62030a061e0266ea115a87a15066922559babe64dd4b72523ca83325825be6"


def prepare(romd, keys, code):
    expected = {CODE: BLOCK, DIRECT_CODE: DIRECT_BLOCK}.get(sha256(code).hexdigest())
    require(expected, "Unexpected probe")
    block = bytearray(build(romd, keys))
    used = verify(romd, block, keys)
    require(used == 6892 and used+len(code) <= 8192-TAIL, "Wrong code position")
    block[TAIL+used:TAIL+used+len(code)] = code
    struct.pack_into(">I", block, 0, block_sum(block[4:]))
    carrier(block)
    require(sha256(block).hexdigest() == expected, "Wrong packed read")
    return bytes(block)


def transfer(rows, intervals, base, block, begin, end):
    loads = []
    for line in rows.splitlines():
        x = line.split()
        require(len(x) == 9 and x[7] == b"same", "Bad loader record")
        if x[3] == b"ROMD.BIN" and int(x[4]) < SOURCE+4 and SOURCE < int(x[4])+int(x[5]):
            loads.append(x)
    require(len(loads) == 1, "Expected one source read")
    load, = loads
    done = int(load[0])
    require(begin <= done < end and load[1:8] ==
            [b"S", b"read", b"ROMD.BIN", b"5412", b"4", b"8192", b"same"]
            and int(load[8], 16) == digest(block), "Incorrect carrier delivery")
    spans = [(a, b, label, offset, n) for a, b, label, (offset, n) in intervals
             if offset < base+SOURCE+4 and base+SOURCE < offset+n]
    require(len(spans) == 1 and begin <= spans[0][0] <= spans[0][1] <= done
            and spans[0][2:] == ("first_data", base+SOURCE, 4), "Unexpected source command")
    return done


def audit_calls(data, marks, keys, delivered, start, active, *, direct=False):
    requests(data, delivered, start)
    lines = iter(marks.splitlines())
    def event(label=None):
        row = next(lines, b"").split()
        require(len(row) == 7 and (label is None or row[0] == label), "Missing packet event")
        return row[0], tuple(map(int, row[1:]))
    if direct:
        _, opened = event(b"direct" if active else b"passive")
        _, ready = event(b"resident")
        require(opened[2] > 0 and ready[2] == opened[2]+1
                and opened[0] <= delivered <= ready[0], "Bad direct read")
    else:
        _, opened = event(b"install" if active else b"control")
        _, ready = event(b"ready")
        require(opened[2] == ready[2] and delivered <= opened[0] <= ready[0], "Bad copy")
    require(opened[1] == ready[1] == 1 and opened[3:] == ready[3:] == (0, 0, 0)
            and ready[0] < start, "Bad installation")
    resident = False
    served, indices, counts = [], [], Counter()
    loads = 0
    for pos in range(0, len(data), 2*RECORD):
        index, t, step, op, arg, off, size, dest, _, caller = struct.unpack_from(">10I", data, pos)
        _, end, end_step, _, _, _, _, _, hit, _ = struct.unpack_from(">10I", data, pos+RECORD)
        loads += op == LOAD
        if direct and index == opened[2]:
            require((step, end_step, op, arg, off, size, hit) == (1, 1, LOAD, 1089, 0, 2048, 0)
                    and end <= opened[0], "Wrong direct read trigger")
        if index == ready[2]:
            source = 0x202369ec if direct else 0x2ee504
            require((step, end_step, op, arg, off, caller) ==
                    (1, 1, PUT, 0x2442, source, PACKED_PUT), "Wrong insertion")
            if direct:
                require(t == ready[0], "Wrong direct insertion time")
            else:
                require((t, end) == (opened[0], ready[0]), "Wrong copy time")
            resident = True
        if not (active and op == LOAD and t >= start and size == 1024 and off in (0, 1024)):
            continue
        tag, row = event()
        half = 2*arg + off//1024
        require(resident and row[:5] == (end, end_step, index, half, dest)
                and row[5] in (0, 1), "Wrong lookup")
        expected = b"pass" if row[5] else b"hit" if half in keys else b"miss"
        require(tag == expected and hit == (expected != b"miss"), "Wrong lookup result")
        if tag == b"hit":
            served.append((step-1, half))
            indices.append(loads-1)
        counts[tag.decode()] += 1
    require(resident and next(lines, None) is None and (counts or not active),
            "Incomplete or unexpected packet history")
    return dict(direct=direct, copy_fields=0 if direct else ready[0]-opened[0],
                ready=ready[0], counts=counts,
                served=served, load_indices=indices)


def audit(read, log, files, sizes, romd, block, keys, mode):
    require(mode in ("stock", "control", "active"), "Unknown experiment")
    f, _ = step_records(read("step.tsv"), 4000)
    onset = music(read, f[0])
    raw = read("ranks.bin")
    base, = (a for a, _, name in files if name == "ROMD.BIN")
    with log.open(encoding="ascii") as stream:
        spans = list(commands(stream, files, f[0]-60))
    source = romd[SOURCE*2048:(SOURCE+4)*2048] if mode == "stock" else block
    delivered = transfer(read("ldchk.tsv"), spans, base, source, f[0], f[1])
    window = screen(read("keep.tsv"), sizes, 3, blocks=True)
    require(0 not in window["first_conflict"], "Low RAM reclaimed")
    requests(raw, f[0], f[-1])
    result = dict(mode=mode, delivery=delivered, first_music=onset, first_update=f[1],
                  checked_hits=check_answers(raw, read("verifiedHits.bin"), romd),
                  after_1500=f[4000]-f[1500])
    if mode != "stock":
        direct = sha256(block).hexdigest() == DIRECT_BLOCK
        marks = read("pad209.tsv" if direct else "pad206.tsv")
        result.update(audit_calls(raw, marks, keys, delivered, onset, mode == "active",
                                  direct=direct))
    return result


def fight_window(read):
    # Ymir can complete a second update on the terminal refresh. Validate
    # both, then limit only the step table to the requested 4000 updates.
    raw = read("step.tsv")
    extra = len(raw.splitlines()) == 4003
    fields, _ = step_records(raw, 4000 + int(extra))
    if not extra:
        return read, False
    require(fields[-1] == fields[-2], "Capture continued beyond the last field")
    clipped = b"".join(raw.splitlines(keepends=True)[:-1])
    return lambda name: clipped if name == "step.tsv" else read(name), True


def run(before, after, logs, files, table, sizes, romd, keys, code, origin, modes):
    require(modes in (("stock", "active"), ("stock", "control"), ("control", "active")),
            "Invalid pairing")
    block = prepare(romd, keys, code)
    before, extra_before = fight_window(before)
    after, extra_after = fight_window(after)
    checks = [audit(read, log, files, sizes, romd, block, keys, mode)
              for read, log, mode in zip((before, after), logs, modes, strict=True)]
    for check, extra in zip(checks, (extra_before, extra_after)):
        check["extra_step_same_field"] = extra
    if modes[0] == "control":
        require(checks[0]["first_music"] == checks[1]["first_music"], "Different key-on")
        for name in ("ldchk.tsv", "snd.tsv"):
            def prefix(read):
                return [line for line in read(name).splitlines() if line.split()[0].isdigit()
                        and int(line.split()[0]) < checks[0]["first_music"]]
            require(prefix(before) and prefix(before) == prefix(after), "Changed opening")
    def paired(read, keep, transfers, table, fields, log):
        return program_requests(keep, transfers, table), checks
    result = compare(before, after, logs, files, table, None, origin, 5, package_audit=paired)
    # A packet can repeatedly serve a window stock would have cached once.
    # Match by LOAD ordinal, since the number of interleaved PUTs changes.
    if modes[1] == "active":
        stop = step_records(before("step.tsv"), 4000)[0][-1]
        stock = load_history(before("ranks.bin"), stop)
        trial = checks[1]
        saved = []
        for i, (step, half) in zip(trial["load_indices"], trial["served"], strict=True):
            require(i < len(stock) and stock[i][0] == (step, half//2, half%2*1024, 1024),
                    "Unmatched packet answer")
            if not stock[i][1]:
                saved.append((step, half))
        trial["served_on_original_miss"] = saved
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("code", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--logs", nargs=2, type=Path, required=True)
    parser.add_argument("--train", nargs=3, type=Path, required=True,
                        metavar=("DIR35000", "DIR8240", "DIR17100"))
    parser.add_argument("--origin", type=int, required=True, choices=(3948, 23000, 30200))
    parser.add_argument("--modes", nargs=2, default=("stock", "active"))
    args = parser.parse_args()
    with args.image.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        ovl = get("OVL.BIN")
        sizes = requirements(ovl, get("CART.BIN"))
        romd = get("ROMD.BIN")
    def reader(folder):
        return lambda name: (folder/name).read_bytes()
    keys = select(romd, [sample(reader(p), sizes, o)
                         for p, o in zip(args.train, ORIGINS, strict=True)])
    result = run(reader(args.before), reader(args.after), args.logs, files, programs(ovl), sizes,
                 romd, keys, args.code.read_bytes(), args.origin, tuple(args.modes))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
