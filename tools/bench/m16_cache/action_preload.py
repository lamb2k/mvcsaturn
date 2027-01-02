"""Screen early placement of the action package against fixed low RAM slot use."""
import argparse
import json
from pathlib import Path
import struct

from action_blocks import BLOCKS
from compare import require, step_records
from drive_overlap import directory
from program_slots import LIMITS
from slot_pressure import BASES, EMPTY, directory as programs

SECTOR = 2048


def block_sum(data):
    total = 0x524f4d44
    for word, in struct.iter_unpack(">I", data):
        total = (((total << 1) | (total >> 31)) + word) & 0xffffffff
    return total


FRAGMENTS = (0, 5*SECTOR, 10*SECTOR, 17*SECTOR)


def restore(blob, index, *, blocks=None):
    """Recover a whole original block, including the exact original header."""
    blocks = BLOCKS if blocks is None else blocks
    require(len(blob) == FRAGMENTS[-1] and 0 <= index < len(blocks) <= 7, "Bad action package")
    start = 128*(index+1)
    sector, count = struct.unpack_from(">HH", blob, start)
    require(sector == blocks[index] and 1 <= count <= 8, "Bad block directory")
    first = 8+4*count
    result = bytearray(8192)
    result[:first] = blob[start+4:start+4+first]
    checksum, n, reserved = struct.unpack_from(">IHH", result)
    require(n == count and not reserved, "Invalid block metadata")
    for j in range(n):
        src, length = struct.unpack_from(">HH", blob, start+48+4*j)
        dest = 4*struct.unpack_from(">H", result, 10+4*j)[0]
        limit = 4*struct.unpack_from(">H", result, 14+4*j)[0] if j+1 < n else 8192
        require(1024 <= src and src%4 == length%4 == 0 and length > 0 and
                any(a <= src < src+length <= b for a, b in zip(FRAGMENTS, FRAGMENTS[1:])),
                "Bad or split payload")
        require(first <= dest < dest+length <= limit <= 8192, "Block overflow")
        result[dest:dest+length] = blob[src:src+length]
    require(block_sum(result[4:]) == checksum, "Changed block contents")
    return bytes(result)


def placement(lengths):
    """Use one placement rule for sizing and serialization."""
    cursors = [1024, *FRAGMENTS[1:-1]]
    location = {}
    for tag in sorted(lengths, key=lambda t: (-lengths[t], t)):
        slot = next((j for j, p in enumerate(cursors) if p+lengths[tag] <= FRAGMENTS[j+1]), None)
        if slot is None:
            return None
        location[tag] = cursors[slot]
        cursors[slot] += lengths[tag]
    return location, [end-p for end, p in zip(FRAGMENTS[1:], cursors)]


def compact(romd, *, blocks=None):
    """Pack up to seven blocks without duplicating identical stored sectors."""
    blocks = BLOCKS if blocks is None else blocks
    require(1 <= len(blocks) <= 7 and len(set(blocks)) == len(blocks)
            and all(0 <= k <= 65535 and k % 4 == 0 for k in blocks),
            "Invalid block selection")
    blob = bytearray(FRAGMENTS[-1])
    pieces = {}
    records = []
    for i, sector in enumerate(blocks):
        block = romd[sector*SECTOR:sector*SECTOR+8192]
        require(len(block) == 8192, "Short source block")
        checksum, n, reserved = struct.unpack_from(">IHH", block)
        require(1 <= n <= 8 and not reserved and block_sum(block[4:]) == checksum,
                "Bad source block")
        start = 128*(i+1)
        struct.pack_into(">HH", blob, start, sector, n)
        blob[start+4:start+12+4*n] = block[:8+4*n]
        entries = [struct.unpack_from(">HH", block, 8+4*j) for j in range(n)]
        entries.append((0, 2048))
        for j, ((tag, a), (_, b)) in enumerate(zip(entries, entries[1:])):
            require(2+n <= a < b <= 2048, "Bad source offset")
            chunk = block[4*a:4*b]
            old = pieces.get(tag, chunk)
            require(old.rstrip(b"\0") == chunk.rstrip(b"\0"), "Inconsistent stored sector")
            pieces[tag] = min(old, chunk, key=len)
            records.append((start+48+4*j, tag))
    plan = placement({tag: len(chunk) for tag, chunk in pieces.items()})
    require(plan is not None, "Preload too large")
    location, spare = plan
    for tag, pos in location.items():
        data = pieces[tag]
        blob[pos:pos+len(data)] = data
    for pos, tag in records:
        struct.pack_into(">HH", blob, pos, location[tag], len(pieces[tag]))
    for i, sector in enumerate(blocks):
        require(restore(blob, i, blocks=blocks) == romd[sector*SECTOR:sector*SECTOR+8192],
                "Reconstruction failed")
    return bytes(blob), dict(occurrences=len(records), distinct=len(pieces),
                             data_bytes=sum(map(len, pieces.values())),
                             spare=spare)


def layout(stage, *, blocks=False):
    # Program 14 spans the first two fragments. The following four sectors
    # carry data and metadata. Keep 209 separate so it can expire by itself.
    require(stage in (0, 3), "Untested stage")
    third = 2 if stage == 3 else 3
    return [(slot, LIMITS[slot]-count*SECTOR, count) for slot, count in
            ((0, 5), (1, 5), (third, 7 if blocks else 9))]


def requirements(ovl, cart):
    require(len(cart) == 4194304, "Unexpected cartridge image")
    table = programs(ovl)
    require(table[246] == (14, 6) and table[1286] == (209, 9), "Different programs")
    budgets = struct.unpack_from(">240H", cart, 0x6eaec)
    kinds = cart[0x6e9fc:0x6e9fc+240]
    result = {}
    for g, sectors in table.values():
        size = struct.unpack_from(">H", ovl, 14+8*g)[0]
        require(size <= budgets[g]*16 and kinds[g] in (0, 1), "Invalid program table")
        if kinds[g] == 0:
            result[g] = max(budgets[g]*16, sectors*SECTOR)
    return result


def screen(keep, sizes, stage, *, blocks=False):
    plan = layout(stage, blocks=blocks)
    invalid = {}
    high = [0]*4
    first = None
    previous = None
    triggers = []

    def account(slot, group, step):
        if group == EMPTY:
            return
        require(group in sizes, "Unexpected low RAM resident")
        high[slot] = max(high[slot], sizes[group])
        for index, start, _ in plan:
            if index == slot and sizes[group] > start:
                invalid.setdefault(slot, (step, group))

    for line in keep.splitlines():
        row = line.split(b"\t")
        require(len(row) == 20, "Missing slot snapshot")
        step = int(row[1])-1
        if not 0 <= step < 4000:
            continue
        if first is None:
            first = step
        slots = [tuple(map(int, x.split(b":"))) for x in row[16].split()[:4]]
        require(tuple(s[1] for s in slots) == BASES, "Moved low RAM slot")
        for j, (g, _, _, _) in enumerate(slots):
            account(j, g, step)
        group, addr = map(int, row[4:6])
        if row[2:4] == [b"load", b"0"] and addr in BASES:
            j = BASES.index(addr)
            require(int(row[6]) == LIMITS[j], "Slot resized")
            account(j, group, step)
        if row[2:4] == [b"group", b"0"]:
            if previous == (step, 207) and group == 14:
                triggers.append(step)
            previous = (step, group)
    require(first == 0, "Missing opening slots")
    return dict(fragments=plan, first_conflict=invalid, triggers=triggers,
                windows_clear=[all(t+8 <= step for step, _ in invalid.values()) for t in triggers],
                margins=[start-high[j] for j, start, _ in plan])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iso", type=Path)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--last", type=int, choices=(4000, 4100), default=4000)
    parser.add_argument("--blocks", action="store_true",
                        help="Check 17 sectors of shared data instead of the 19-sector program pair")
    args = parser.parse_args()
    with args.iso.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*SECTOR)
            return image.read((b-a)*SECTOR)
        sizes = requirements(get("OVL.BIN"), get("CART.BIN"))
        if args.blocks:
            _, budget = compact(get("ROMD.BIN"))
    step_records((args.recording/"step.tsv").read_bytes(), args.last)
    ram = (args.recording/"ram0.bin").read_bytes()
    require(len(ram) == 65536 and struct.unpack_from(">4H", ram, 0x40b0) in
            ((18, 36, 38, 2), (18, 36, 38, 40)), "Unexpected matchup")
    result = screen((args.recording/"keep.tsv").read_bytes(), sizes, ram[0x4113], blocks=args.blocks)
    if args.blocks:
        result["budget"] = budget
    print(json.dumps(result, indent=2))
