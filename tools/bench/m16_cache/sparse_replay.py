"""Exercise the unlinked C reader against original bytes. Never write a bank to disk."""
import argparse
from collections import Counter
import ctypes as ct
import json
from pathlib import Path
import struct
import sys

from compare import require, step_records
from drive_overlap import directory
from granule_budget import PAGE, packed_groups, preloaded, reads, unit
from granule_profile import checked_tables, requests

PREFIX = 408
ENTRY = struct.Struct(">HIHH")


def bank(blocks, cache=False, *, reserve_pages=None):
    """One sorted directory page and scattered, individually addressable payloads."""
    start = (PREFIX + ENTRY.size*len(blocks) + 3) & ~3
    require(start <= PAGE, "Directory too large")
    pages = [bytearray(PAGE)]
    cursor = [start]
    records = {}
    for group, mask, data in sorted(blocks, key=lambda r: (-len(r[2]), r[0])):
        require(0 <= group < 2048 and group not in records and 0 < mask < 2**32
                and 0 < len(data) <= 64*mask.bit_count(), "Bad group")
        length = (len(data)+3) & ~3
        choices = [(PAGE-x, j) for j, x in enumerate(cursor) if x+length <= PAGE]
        if not choices:
            require(len(pages) < (30 if cache else 31), "Bank too large")
            pages.append(bytearray(PAGE))
            cursor.append(0)
            page = len(pages)-1
        else:
            _, page = min(choices)
        offset = cursor[page]
        pages[page][offset:offset+len(data)] = data
        records[group] = mask, (page*PAGE+offset)//4, len(data)
        cursor[page] += length
    if reserve_pages is not None:
        require(cache == "shared" and len(pages) <= reserve_pages <= 30, "Invalid page reservation")
        while len(pages) < reserve_pages:
            pages.append(bytearray(PAGE))
            cursor.append(0)
    version = {"tail": 3, "main": 4, "shared": 5}.get(cache, 2 if cache else 1)
    struct.pack_into(">4H", pages[0], 0, 0x5347, version, len(records), len(pages))
    for i, group in enumerate(sorted(records)):
        ENTRY.pack_into(pages[0], PREFIX+i*ENTRY.size, group, *records[group])
    if version == 5:
        require(cursor[-1] <= 2048, "Last payload page has no room for scratch")
        pages.append(memoryview(pages[-1])[2048:])
        pages.append(bytearray(PAGE))
        return pages, sum(cursor)
    pages.append(bytearray(PAGE))
    if version == 4:
        require(cursor[-1] <= 768, "Last payload page has no room for the main cache")
        pages.append(memoryview(pages[-2])[768:])
    elif cache:
        pages.append(bytearray(1792 if version == 3 else PAGE))
    return pages, sum(cursor)


class Reader:
    def __init__(self, library, pages, *, borrow=False):
        version = pages[0][3]
        require(not borrow or version == 5, "Borrow requires shared scratch")
        self.borrow = borrow
        require(2 <= len(pages) <= 32 and all(len(p) == PAGE for p in pages[:-2])
                and len(pages[-2]) == (2048 if version == 5 else PAGE)
                and version in (1, 2, 3, 4, 5)
                and len(pages[-1]) == {3: 1792, 4: 3328}.get(version, PAGE)
                and int.from_bytes(pages[0][6:8], "big") == len(pages)-(1 if version == 1 else 2),
                "Wrong page count")
        self.buffers = [(ct.c_ubyte*len(p)).from_buffer(p) for p in pages]
        self.base = ct.addressof(self.buffers[0])
        self.table = (ct.c_void_p*len(pages))(*(ct.addressof(b) for b in self.buffers))
        if version == 5:
            require(self.table[-2] == self.table[-3]+2048, "Wrong scratch address")
        self.function = ct.CDLL(str(library)).sparse_read
        self.function.argtypes = [ct.POINTER(ct.c_void_p), ct.c_uint, ct.c_uint, ct.c_uint]
        self.function.restype = ct.c_void_p

    def get(self, address, size, context=0):
        ptr = self.function(self.table, address, size, context)
        self.slot = None
        if not ptr:
            return None
        if self.borrow and size == 64 and address%64 == 0:
            slot, offset = divmod(ptr-self.table[-1], 64)
            key = address//64
            require(context == offset == 0 and slot//6 == ((key ^ (key >> 5) ^ (key >> 10)) & 7),
                    "Wrong borrowed line")
            tag = self.table[-1]+3072+slot*4
            require(ct.string_at(tag, 3) == key.to_bytes(2, "big")+b"\1", "Wrong borrowed tag")
            self.slot = slot
        else:
            require(ptr == self.base+144+68*context+address%4, "Wrong return address")
        return ct.string_at(ptr, size)


def trace(read, last):
    require(last in (4000, 4100), "Unexpected recording length")
    fields, _ = step_records(read("step.tsv"), last)
    end = fields[4000]
    raw = read("gran67.tsv")
    keys = reads(raw, end)
    samples = []
    for line in raw.splitlines():
        row = line.split()
        if row[2] == b"key" and int(row[0]) < end:
            samples.append(tuple(map(int, row[3:5])))
    fills, excluded = requests(read, last, before=end)
    return keys, samples, [(a, n) for a, n, _ in fills], excluded


def select(tables, traces):
    """Also keep both halves of a read the original mappings cannot serve together."""
    locations = {key: (t, i) for t, table in enumerate(tables) for i, key in enumerate(table)}
    chosen = set()
    for seen, samples, fills, _ in traces:
        chosen.update(seen - locations.keys())
        for address, n in samples:
            if address%64+n <= 64:
                continue
            k = address//64
            left = locations.get(k)
            if left is None or locations.get(k+1) != (left[0], left[1]+1):
                chosen.update((k, k+1))
        for address, n in fills:
            chosen.update(range(address//64, (address+n+63)//64))
    require(0x5500 not in chosen, "Title key is reserved")
    return chosen


def check(reader, data, chosen, address, n, context):
    keys = range(address//64, (address+n+63)//64)
    result = reader.get(address, n, context)
    require((result is not None) == all(k in chosen for k in keys), "Coverage mismatch")
    if result is None:
        return False
    raw = b"".join(unit(data, k) for k in keys)
    require(result == raw[address%64:address%64+n], "Wrong bytes")
    return True


def sequence(read, last, data, resident, chosen, blocks, library):
    """Compare decompression work on just the observed stage-table returns."""
    require(last in (4000, 4100), "Unexpected recording length")
    fields, _ = step_records(read("step.tsv"), last)
    readers = []
    for cache in (False, True, "tail"):
        pages, _ = bank(blocks, cache)
        readers.append((Reader(library, pages), pages[0], Counter()))
    skipped = served = missed = 0
    prior = 0
    for line in read("reads68.tsv").splitlines():
        field, step, address, n, dst = map(int, line.split())
        require(prior <= field and 1 <= step <= last+1 and 1 <= n <= 64
                and 0 <= address <= 4194304-n and 0x27ebc00 <= dst <= 0x27f3900-n,
                "Unsupported stage return")
        prior = field
        if not fields[5] <= field < fields[4000]:
            continue
        if all(k in resident for k in range(address//64, (address+n+63)//64)):
            skipped += 1
            continue
        for reader, header, counts in readers:
            before = int.from_bytes(header[12:16], "big")
            hit = check(reader, data, chosen, address, n, 0)
            counts[step] += int.from_bytes(header[12:16], "big") - before
        served += hit
        missed += not hit
    require(served and readers[0][2].total(), "Need stage hits and M16_SPARSE_COUNT")
    return dict(resident=skipped, served=served, missed=missed,
                expansions=[c.total() for _, _, c in readers],
                peak_per_step=[max(c.values()) for _, _, c in readers])


def exercise(data, romg, training, held_out, pack, library, cache=False, sequences=()):
    tables = checked_tables(romg, (991, 194, 458, 880))
    resident = preloaded(romg, data)
    require(len(resident) == 3362, "Unexpected preloads")
    chosen = select(tables, training)
    blocks = packed_groups(data, chosen, pack)
    pages, used = bank(blocks, cache)
    reader = Reader(library, pages)
    # Test presence AND absence on every key, including the holes within groups.
    for k in range(65536):
        check(reader, data, chosen, k*64, 64, k%2)
    def replay(traces):
        counts = []
        for _, samples, fills, excluded in traces:
            row = {}
            for label, calls in (("key_classes", samples), ("fills", fills)):
                hits = sum(check(reader, data, chosen, a, n, i%2)
                           for i, (a, n) in enumerate(calls))
                row[label] = dict(served=hits, total=len(calls))
            row["excluded"] = dict(excluded)
            counts.append(row)
        return counts
    work = [sequence(read, last, data, resident, chosen, blocks, library)
            for read, last in sequences]
    return dict(keys=len(chosen), duplicates=len(chosen & resident), groups=len(blocks), work=work,
                used=used, pages_with_scratch=sum(len(p) == PAGE for p in pages),
                allocated_bytes=sum(map(len, pages)), training=replay(training),
                held_out=replay(held_out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("--cache", choices=("full", "tail"))
    parser.add_argument("--sequence", nargs=2, action="append", default=[], metavar=("DIR", "LAST"))
    parser.add_argument("--train", nargs=2, action="append", required=True, metavar=("DIR", "LAST"))
    parser.add_argument("--check", nargs=2, action="append", default=[], metavar=("DIR", "LAST"))
    args = parser.parse_args()
    def collect(rows):
        return [trace(lambda f: (Path(folder)/f).read_bytes(), int(last)) for folder, last in rows]
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "maker" / "data"))
    from romd_blk import pack
    with args.image.open("rb") as iso:
        files = directory(iso)
        def file(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            iso.seek((a-150)*2048)
            return iso.read((b-a)*2048)
        sequences = [(lambda f, d=Path(folder): (d/f).read_bytes(), int(last))
                     for folder, last in args.sequence]
        result = exercise(file("ROMD.BIN"), file("ROMG.BIN"), collect(args.train),
                          collect(args.check), pack, args.library.resolve(), args.cache, sequences)
    print(json.dumps(result, indent=2))
