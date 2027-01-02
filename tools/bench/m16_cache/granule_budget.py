"""Size a lossless 64-byte game-data supplement from Trial 4 read observations."""
import argparse
import json
from pathlib import Path
import struct
import sys

from compare import requests, require, step_records
from drive_overlap import directory
from fight_budget import decode
from granule_profile import checked_tables
from preload_replay import FULL, history

# Each directory entry points to one payload within a single 4 KiB page.
# Logical 2 KiB group, 32 presence bits, page, byte offset, byte length.
ENTRY = struct.Struct(">HIHHH")
PAGE = 4096
# Header, up to 64 page addresses and two independent 128-byte return buffers.
PREFIX = 16 + 64*4 + 2*128


def reads(trace, end):
    """The probe records the first access per key and boundary class since opening."""
    keys = set()
    previous = (0, 0)
    for line in trace.splitlines():
        row = line.split()
        require(len(row) >= 3 and row[2] in (b"enter", b"fill", b"key"), "Bad event")
        field, step = map(int, row[:2])
        require(field >= previous[0] and step >= previous[1] and step > 0, "Bad sequence")
        previous = (field, step)
        if row[2] != b"key" or field >= end:
            continue
        require(len(row) == 6, "Bad key event")
        address, n = map(int, row[3:5])
        require(0 < n <= 64 and 0 <= address < address+n <= 4194304, "Unsupported read")
        keys.update(range(address // 64, (address+n+63) // 64))
    require(keys, "No data keys")
    return keys


def unit(data, key):
    require(0 <= key < 65536, "Invalid data key")
    start = key//64*6144 + key%64*64
    require(start+64 <= len(data), "Short data file")
    return data[start:start+64]


def shared_masks(sources):
    """Intersect available 256-byte units across fields and program transitions."""
    shared = None
    for read, last in sources:
        require(last in (4000, 4100), "Unexpected recording length")
        fields, _ = step_records(read("step.tsv"), last)
        for _, mask in history(read, fields[0], fields[4000]-1):
            if shared is None:
                shared = mask.copy()
            else:
                shared = {p: bits & mask[p] for p, bits in shared.items() if p in mask}
    require(shared is not None, "Missing occupancy records")
    return {p: bits for p, bits in shared.items() if bits}


def room(sources):
    return sorted(p for p, bits in shared_masks(sources).items() if bits == FULL)


def preloaded(romg, romd, sectors=(991, 194, 458, 880)):
    tables = checked_tables(romg, sectors)
    result = set()
    for sector, keys in zip(sectors, tables):
        offset = sector*2048
        start = offset + struct.unpack_from(">I", romg, offset+4)[0]
        for i, k in enumerate(keys):
            require(romg[start+64*i:start+64*i+64] == unit(romd, k), "Preload mismatch")
            result.add(k)
    return result


def packed_groups(data, keys, pack):
    groups = {}
    for k in keys:
        group, bit = divmod(k, 32)
        groups[group] = groups.get(group, 0) | (1 << bit)
    blocks = []
    for group, mask in groups.items():
        raw = b"".join(unit(data, group*32+i) for i in range(32) if mask & (1 << i))
        encoded = pack(raw)
        payload = encoded if len(encoded) < len(raw) else raw
        blocks.append((group, mask, payload))
    return blocks


def supplement(data, keys, pack):
    """Measure scattered pages. Keep the entire index and all payloads in memory only."""
    blocks = packed_groups(data, keys, pack)
    groups = {group: mask for group, mask, _ in blocks}

    # A flat virtual directory spans pages, with no split records.
    per_page = PAGE // ENTRY.size
    first = (PAGE-PREFIX) // ENTRY.size
    def location(i):
        if i < first:
            return 0, PREFIX+i*ENTRY.size
        return 1+(i-first)//per_page, ((i-first) % per_page)*ENTRY.size

    pages = [bytearray(PAGE)]
    cursor = [PREFIX]
    for i in range(len(groups)):
        page, offset = location(i)
        if page == len(pages):
            pages.append(bytearray(PAGE))
            cursor.append(0)
        cursor[page] = offset+ENTRY.size
    positions = {}
    for group, mask, payload in sorted(blocks, key=lambda b: (-len(b[2]), b[0])):
        length = (len(payload)+3) & ~3
        choices = [(PAGE-x, j) for j, x in enumerate(cursor) if x+length <= PAGE]
        if not choices:
            pages.append(bytearray(PAGE))
            cursor.append(0)
            page = len(pages)-1
        else:
            _, page = min(choices)
        offset = cursor[page]
        pages[page][offset:offset+len(payload)] = payload
        positions[group] = page, offset, len(payload)
        cursor[page] += length

    require(len(pages) <= 64, "Too many payload pages")
    for i, group in enumerate(sorted(groups)):
        page, offset = location(i)
        ENTRY.pack_into(pages[page], offset, group, groups[group], *positions[group])

    # Re-read through the serialized index and compare every byte against the original.
    verified = set()
    for i in range(len(groups)):
        page, offset = location(i)
        group, mask, src, pos, count = ENTRY.unpack_from(pages[page], offset)
        require(pos+count <= PAGE and count > 0, "Bad payload")
        out = decode(bytes(pages[src][pos:pos+count]), 64*mask.bit_count())
        for j in range(32):
            if mask & (1 << j):
                k = group*32+j
                start = 64*(mask & ((1 << j)-1)).bit_count()
                require(out[start:start+64] == unit(data, k), "Supplement mismatch")
                verified.add(k)
    require(verified == keys, "Missing keys")
    # One more page for two 2048-byte decode buffers.
    return dict(keys=len(keys), groups=len(groups), raw_bytes=len(keys)*64,
                occupied_bytes=sum(cursor), pages_with_scratch=len(pages)+1,
                allocated_bytes=(len(pages)+1)*PAGE)


def whole_loads(loads, keys, data):
    """Necessary byte coverage if the existing loader still asks for full runs."""
    total = complete = 0
    for sector, offset, size in loads:
        page, part = divmod(sector, 3)
        pos = 2048*part+offset
        require(0 <= page < 1024 and 0 <= offset < 2048 and offset % 64 == 0
                and size in (1024, 2048, 4160) and pos+size <= 4160, "Unknown load")
        first = page*64 + pos//64
        if pos+size > 4096:
            tail = page*6144+4096
            require(data[tail:tail+64] == unit(data, (page+1)*64), "Different piece tail")
        total += 1
        complete += all(k in keys for k in range(first, first+size//64))
    return dict(total=total, complete=complete)


def control_loads(sources):
    for read, last in sources:
        fields, _ = step_records(read("step.tsv"), last)
        for key, _, timed in requests(read("ranks.bin"), fields[5], fields[4000]):
            if timed:
                yield key


def report(romd, romg, histories, pack, controls=None):
    resident = preloaded(romg, romd)
    require(len(resident) == 3362, "Wrong Trial 4 preloads")
    all_keys = set().union(*histories)
    exclusive = [len(h - resident - set().union(*histories[:i], *histories[i+1:]))
                 for i, h in enumerate(histories)]
    result = dict(original_keys=len(resident), observed_keys=len(all_keys),
                  exclusive_keys=exclusive, supplement=supplement(romd, all_keys-resident, pack))
    if controls:
        masks = shared_masks(controls)
        result["shared_pages"] = sorted(p for p, bits in masks.items() if bits == FULL)
        result["partial_pages"] = {p: hex(bits) for p, bits in masks.items() if bits != FULL}
        result["whole_loads"] = whole_loads(control_loads(controls), all_keys | resident, romd)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--run", nargs=2, required=True, action="append", metavar=("DIR", "LAST"))
    parser.add_argument("--control", nargs=2, action="append", metavar=("DIR", "LAST"),
                        help="Original cache occupancy, independent of the probe runs")
    args = parser.parse_args()
    histories = []
    for folder, last in args.run:
        path = Path(folder)
        require(int(last) in (4000, 4100), "Unexpected recording length")
        fields, _ = step_records((path/"step.tsv").read_bytes(), int(last))
        histories.append(reads((path/"gran67.tsv").read_bytes(), fields[4000]))
    with args.image.open("rb") as iso:
        files = directory(iso)
        def file(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            iso.seek((a-150)*2048)
            return iso.read((b-a)*2048)
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
        from romd_blk import pack
        controls = [(lambda f, d=Path(folder): (d/f).read_bytes(), int(last))
                    for folder, last in args.control or []]
        result = report(file("ROMD.BIN"), file("ROMG.BIN"), histories, pack, controls)
    print(json.dumps(result, indent=2))
