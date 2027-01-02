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


def verify_source(get):
    """Rebuild the three checksums in memory from the stock sound table and files."""
    table = get("SNDTAB.BIN")
    clips, _, _ = metadata(table)
    sizes = {clip: size for clip, _, size in (*RING, PIN)}
    files = {}
    order = ((481, 422, 611), (301, 623), (329,))
    for ids, (_, sectors, expected) in zip(order, PARTS, strict=True):
        block = bytearray()
        for clip in ids:
            bank, offset, size, _ = clips[clip]
            length, = struct.unpack_from(">H", table, 9422+10*clip+4)
            require(size == sizes[clip], "Unexpected sample length")
            if bank not in files:
                files[bank] = get(f"SND{2*bank:02}.BIN")
            require(offset+length <= len(files[bank]), "Short sample file")
            block.extend(files[bank][offset:offset+length])
            if length % 2:
                block.append(0)
        require(len(block) <= sectors*2048 and
                loader_sum(block.ljust(sectors*2048, b"\0")) == expected, "Wrong source samples")


def transfer(read, records, close, fields, mode):
    require(mode in ("opening", "later", "unused"), "Invalid original effect 611 timing")
    start, end, step, cursor, cap, *addresses = map(int, read("opening215.tsv").split())
    slots = dict((clip, addr) for clip, addr, _ in (*RING, PIN))
    require(start == close < end < fields[1] and step == 1 and cursor == 39714 and
            cap == 216016 and addresses == list(slots.values()), "Invalid effect layout")
    responses = [r for line in read("ldchk.tsv").splitlines()
                 if start < int((r := line.split())[0]) <= end]
    launches = [r for r in records if start <= int(r[0]) < end]
    require(len(responses) == len(PARTS) and len(launches) == 1, "Unexpected sound transfer count")
    # The eight-sector request starts read-ahead through the end of the file.
    # The next seek identifies how far the drive actually advanced before close.
    cmd, = launches
    following = next((r for r in records if int(r[0]) >= end), None)
    require(cmd[3] == "seek" and int(cmd[0]) == start and int(cmd[5]) == 13786
            and int(cmd[6]) == 31 and cmd[15] == "cut" and int(cmd[14]) == end
            and following and following[3] == "seek" and int(following[4]) == 13786+22,
            "Wrong opening read-ahead")
    previous = start
    for row, (sector, count, checksum) in zip(responses, PARTS, strict=True):
        require(len(row) == 9 and row[1:4] == [b"S", b"read", b"SND06.BIN"] and
                tuple(map(int, row[4:7])) == (sector, count, count*2048) and
                row[7:] == [b"same", checksum], "Wrong sound delivery")
        require(previous <= int(row[0]) <= end, "Unordered sound delivery")
        previous = int(row[0])
    expected = [(i, *entry) for i, entry in enumerate(RING)]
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
                require(0 <= slot < 24 and clip != PIN[0] and size > 0 and
                        207872 <= addr <= PIN[1]-size, "Ring crossed pinned sound")
            snapshot = field
            continue
        clip, due, _, now, address = map(int, row[4:9])
        if clip == PIN[0]:
            require(address == PIN[1], "Pinned sound became unavailable")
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
