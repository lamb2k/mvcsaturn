"""Audit the temporary six-effect opening transfer in the slow Trial 4 model."""
import struct

from compare import require
from partner_preload import loader_sum
from sound_plan import metadata

# (relative sector, sector count, loader checksum) of the temporary SND06 view.
PARTS = ((2, 8, b"af0279719436a934"), (10, 7, b"ad38d8ae812f06a3"),
         (17, 7, b"37e106bfd07da0cc"))
RING = ((481, 207872, 4316), (422, 212188, 4988), (611, 217176, 5364),
        (301, 222540, 11552), (329, 234092, 13494))
PIN = (623, 423888, 2096)
PAIR_PARTS = ((2, 8, b"6b5d3bdd995f6b07"), (10, 7, b"2f6129151fe20b89"), PARTS[2])
PAIR_RING = (*RING[:2], (301, 217176, 11552), (329, 228728, 13494))
PAIR_PINS = ((612, 416320, 2204), (611, 418524, 5364), PIN)


def verify_source(get, *, pin_pair=False):
    """Rebuild the three checksums in memory from the stock sound table and files."""
    table = get("SNDTAB.BIN")
    clips, _, _ = metadata(table)
    sizes = {clip: size for clip, _, size in (*RING, PIN)}
    if pin_pair:
        sizes[612] = 2204
    files = {}
    samples = {}
    for clip, expected_size in sizes.items():
        bank, offset, size, _ = clips[clip]
        length, = struct.unpack_from(">H", table, 9422+10*clip+4)
        require(size == expected_size, "Unexpected sample length")
        if bank not in files:
            files[bank] = get(f"SND{2*bank:02}.BIN")
        require(offset+length <= len(files[bank]), "Short sample file")
        samples[clip] = files[bank][offset:offset+length].ljust(size, b"\0")
    blocks = [samples[481]+samples[422]+samples[611], samples[301]+samples[623], samples[329]]
    if pin_pair:
        blocks[0] += samples[612][:1716]
        blocks[1] += samples[612][1716:]
    for block, (_, sectors, expected) in zip(blocks, PAIR_PARTS if pin_pair else PARTS, strict=True):
        require(len(block) <= sectors*2048 and
                loader_sum(block.ljust(sectors*2048, b"\0")) == expected, "Wrong source samples")


def missed_starts(read, events, clips, end):
    """Locate absent key-ons. A slot reservation or loader response is not a start."""
    missing = [e for e in events if e["delay"] is None]
    if not missing:
        return []
    requests = {}
    previous = {}
    retired = {}
    for line in read("voices.tsv").splitlines():
        row = line.split()
        field = int(row[1])
        if field >= end:
            break
        if row[0] == b"Q":
            clip, due, born, now, address = map(int, row[4:9])
            requests.setdefault((clip, born, due), []).append((field, now-due, address))
        elif row[0] == b"C":
            current = {}
            for part in row[16:]:
                slot, clip, address, size = map(int, part.split(b":"))
                current[slot] = (clip, address, size)
            for slot, (clip, address, size) in previous.items():
                if current.get(slot) != (clip, address, size):
                    replacement = current.get(slot)
                    retired.setdefault(clip, []).append(dict(field=field, slot=slot,
                        replacement=replacement[0] if replacement else None))
            previous = current
    responses = {}
    for line in read("ldchk.tsv").splitlines():
        row = line.split()
        if row[1:3] == [b"S", b"read"] and row[7] == b"same" and int(row[0]) < end:
            sector, count, size = map(int, row[4:7])
            if count*2048 == size:
                responses.setdefault((row[3], sector, count), []).append(int(row[0]))
    results = []
    for e in missing:
        clip, start = e["clip"], e["checked_at"]
        checks = [v for (k, born, _), v in requests.items()
                  if (k, born, v[0][0]) == (clip, e["born"], start)]
        require(len(checks) == 1 and all(a == 0 for _, _, a in checks[0]), "Unresolved voice request")
        last, age, _ = checks[0][-1]
        bank, offset, size, _ = clips[clip]
        sector = offset//2048
        count = (offset+size+2047)//2048-sector
        span = (f"SND{2*bank:02}.BIN".encode(), sector, count)
        response = next((f for f in responses.get(span, []) if f >= start), None)
        prior = next((r for r in reversed(retired.get(clip, [])) if r["field"] <= start), None)
        results.append(dict(clip=clip, occurrence=e["occurrence"], update=e["update"],
                            first=start, last=last, last_delay=age, previous_slot_loss=prior,
                            next_matching_response=response,
                            fields_after_check=None if response is None else response-last))
    return results


def transfer(read, records, close, fields, mode, *, pin_pair=False):
    require(mode in ("opening", "later", "unused"), "Invalid original effect 611 timing")
    start, end, step, cursor, cap, *addresses = map(int, read("opening215.tsv").split())
    parts, ring, pins = (PAIR_PARTS, PAIR_RING, PAIR_PINS) if pin_pair else (PARTS, RING, (PIN,))
    slots = {clip: addr for clip, addr, _ in (*ring, *pins)}
    order = (481, 422, 611, 301, 329, 623, 612) if pin_pair else tuple(slots)
    protected = {clip for clip, _, _ in pins}
    require(start == close < end < fields[1] and step == 1 and cursor == sum(n for _, _, n in ring)
            and cap == pins[0][1]-207872 and addresses == [slots[k] for k in order],
            "Invalid effect layout")
    responses = [r for line in read("ldchk.tsv").splitlines()
                 if start < int((r := line.split())[0]) <= end]
    launches = [r for r in records if start <= int(r[0]) < end]
    require(len(responses) == len(parts) and len(launches) == 1, "Unexpected sound transfer count")
    # The eight-sector request starts read-ahead through the end of the file.
    # The next seek identifies how far the drive actually advanced before close.
    cmd, = launches
    following = next((r for r in records if int(r[0]) >= end), None)
    require(cmd[3] == "seek" and int(cmd[0]) == start and int(cmd[5]) == 13786
            and int(cmd[6]) == 31 and cmd[15] == "cut" and int(cmd[14]) == end
            and following and following[3] == "seek" and int(following[4]) == 13786+22,
            "Wrong opening read-ahead")
    previous = start
    for row, (sector, count, checksum) in zip(responses, parts, strict=True):
        require(len(row) == 9 and row[1:4] == [b"S", b"read", b"SND06.BIN"] and
                tuple(map(int, row[4:7])) == (sector, count, count*2048) and
                row[7:] == [b"same", checksum], "Wrong sound delivery")
        require(previous <= int(row[0]) <= end, "Unordered sound delivery")
        previous = int(row[0])
    expected = [(i, *entry) for i, entry in enumerate(ring)]
    snapshot = end
    displaced = {}
    first, starts = {}, {}
    for line in read("voices.tsv").splitlines():
        row = line.split()
        require(row and row[0] in (b"Q", b"K", b"C"), "Bad voice event")
        field = int(row[1])
        if not end < field <= fields[-1]:
            continue
        if row[0] == b"C":
            require(field == snapshot+1 and list(map(int, row[3:5])) == [207872, cap],
                    "Missing or resized ring")
            entries = [tuple(map(int, part.split(b":"))) for part in row[16:]]
            if field == end+1:
                require(int(row[2]) == 1 and int(row[5]) == cursor and entries == expected,
                        "Wrong opening slots")
            for entry in expected:
                if entry not in entries:
                    displaced.setdefault(entry[1], field)
            for slot, clip, addr, size in entries:
                require(0 <= slot < 24 and clip not in protected and size > 0 and
                        207872 <= addr <= pins[0][1]-size, "Ring crossed pinned sound")
            snapshot = field
            continue
        clip, due, _, now, address = map(int, row[4:9])
        if clip in protected:
            require(address == slots[clip], "Pinned sound became unavailable")
        if clip not in slots or field >= fields[-1]:
            continue
        if row[0] == b"Q" and clip not in first:
            first[clip] = (field, address == slots[clip])
        if row[0] == b"K" and clip not in starts:
            starts[clip] = (field, now-due, address)
    require(snapshot == fields[-1], "Incomplete sound memory trace")
    for clip in (481, 422, 611):
        if clip == 611 and mode != "opening":
            require((clip not in first if mode == "unused" else
                     clip in first and first[clip][0] >= fields[600]), "Changed 611 usage")
            continue
        require(clip in first and clip in starts and first[clip][1] and
                fields[5] <= first[clip][0] <= starts[clip][0] < fields[600 if clip == 611 else 120]
                and starts[clip][1:] == (0, slots[clip]), "Displaced or late opening effect")
    return dict(close=start, returned=end, delivered=[int(row[0]) for row in responses],
                first_slot_change=displaced,
                first_check_and_original_address=first,
                first_starts=starts, protected_snapshots=snapshot-end)
