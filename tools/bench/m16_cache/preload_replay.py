"""Replay recorded game-data requests against an optional, reclaimable preload.

This is a fixed-request experiment. It does not run the game or predict timing.
"""
import argparse
from collections import Counter, OrderedDict
from itertools import groupby
import json
from pathlib import Path
import struct

from compare import LOAD, RECORD, requests, require, step_records
from evictions import entries, ownership

PAGE = 4096
POOL = tuple(range(211, 902))
ARENA = 950
START = 831
FULL = 65535


def blocks(data):
    """Read the original M16 packed sector index and rounded cache copy sizes."""
    require(len(data) == (3840 + 4 * 1333) * 2048, "Expected original M16 ROMD.BIN")
    result = {}
    for start in range(3840 * 2048, len(data), 8192):
        checksum, count, reserved = struct.unpack_from(">IHH", data, start)
        require(1 <= count <= 11 and reserved == 0, "Bad block header")
        total = 0x524f4d44
        for word, in struct.iter_unpack(">I", data[start+4:start+8192]):
            total = (((total << 1) | (total >> 31)) + word) & 0xffffffff
        require(checksum == total, "Bad block sum")
        row = []
        last = 4 + 4 * count
        for i in range(count):
            tag, offset = struct.unpack_from(">HH", data, start + 8 + i * 4)
            key = (tag & 4095) - 1
            units = 1 + ((tag >> 12) & 7)
            # Units describe the rounded cache allocation. Original payloads
            # can end inside the block even if that rounded size would not.
            require(0 <= key < 3840 and last < offset * 4 and
                    offset * 4 + (units - 1) * 256 < 8192, "Bad packed sector")
            # Keep both copies of a repeated neighbour in original rows 528
            # and 739. The second insertion changes recency.
            if key in dict(row):
                require((start // 2048, i, key) in ((5952, 7, 1348), (6796, 7, 1347))
                        and (key, units) in row, "Unexpected duplicate")
            row.append((key, units))
            last = offset * 4
        primary = row[0][0]
        require(primary not in result, "Repeated primary")
        result[primary] = tuple(row)
    return result


def layout(filename):
    path = Path(__file__).with_name(filename)
    result = {}
    lines = [line for line in path.read_text().splitlines() if line and line[0] != "#"]
    require(len(lines) in (3, 7), "Unexpected preload length")
    for i, line in enumerate(lines):
        for key in map(int, line.split()):
            require(0 <= key < 3840 and key not in result, "Bad preload key")
            result[key] = START + 2 * i
    return result


def available(programs, owners, top):
    """Arena addresses here are logical page numbers, separate from the art pool."""
    require(len(owners) == len(POOL) and 0 <= top <= 67 * PAGE, "Unknown memory layout")
    space = {p: FULL for i, p in enumerate(POOL) if not owners[i] and i not in programs}
    tail = (top + 255) // 256
    for j in range(tail // 16, 67):
        space[ARENA + j] = (FULL << max(0, tail - j * 16)) & FULL
    return space


def residency(raw, start, end):
    """Decode field changes. Missing records are allowed only before the active pool."""
    at = field = 0
    pointer = None
    while at < len(raw):
        number, count = struct.unpack_from("<II", raw, at)
        at += 8
        field += 1
        require(number == field and count in (0, 339, 691), "Bad field history")
        if not count:
            continue
        words = struct.unpack_from(f"<{count}I", raw, at)
        at += 4 * count
        top, pages, address = words[:3]
        if pages != len(POOL):
            require(field < start or field > end, "Pool changed during replay")
            continue
        require(count == 691 and address == 0x0245e000, "Unknown pool table")
        pointer = address
        data = struct.pack(">691I", *words)
        require(struct.unpack_from(">691H", data, 1356) == POOL, "Pool map changed")
        # Convert the ownership part to the same form as a program-cache snapshot.
        sample = bytes(1328) + data[716:1356] + data[12:716] + struct.pack(">I", top)
        yield field, sample
    require(pointer and field >= end and at == len(raw), "Truncated field history")


def history(read, start, end):
    mapping = read("rkpg.bin")
    require(struct.unpack_from(">I691H", mapping) == (len(POOL), *POOL), "Unexpected pool")
    field_rows = list(residency(read("residency25.bin"), start, end))
    previous = [i for i, (field, _) in enumerate(field_rows) if field <= start]
    require(previous, "No initial ownership")
    samples = [(f, *ownership(row, mapping)[0][1:]) for f, row in field_rows[previous[-1]:]
               if f <= end]
    samples.extend(r for r in ownership(read("rk.bin"), mapping) if start <= r[0] <= end)
    # Intersect all samples at the same field. Never assume ordering inside it.
    for f, group in groupby(sorted(samples, key=lambda r: r[0]), key=lambda r: r[0]):
        masks = [available(*r[1:]) for r in group]
        current = masks[0]
        for other in masks[1:]:
            current = {p: bits & other[p] for p, bits in current.items() if p in other}
        yield f, current


def trace(read, last):
    require(last in (4000, 4100), "Expected stage 3 recording")
    fields, _ = step_records(read("step.tsv"), last)
    start, end = fields[0], fields[4000]
    raw = read("ranks.bin")
    requests(raw, fields[5], end)
    calls = []
    for i in range(0, len(raw), 2 * RECORD):
        _, field, step, op, key, offset, size = struct.unpack_from(">7I", raw, i)
        if op != LOAD or not start <= field < end:
            continue
        require(0 <= offset < 2048 and key * 2048 + offset + size <= 3840 * 2048,
                "Invalid demand")
        if not calls:
            initial = entries(raw, i)
        hit = struct.unpack_from(">I", raw, i + RECORD + 32)[0]
        calls.append((field, step - 1, key, offset, size, bool(hit)))
    require(calls and calls == sorted(calls, key=lambda r: r[0]), "No ordered calls")
    return fields[5], calls, initial, list(history(read, start, end))


def replay(record, rows, table, mode, warm=True):
    """Model full-sector hits only. Multi-sector requests use the normal path."""
    require(mode in ("stock", "staged", "fixed", "reclaim"), "Unknown policy")
    require(bool(table) == (mode != "stock"), "Wrong table for policy")
    begin, calls, initial, changes = record
    live = set(table.values())
    occupied = Counter()
    cache = OrderedDict()
    misses = set()
    pages, space = [], {}
    stats = Counter()
    cursor = 0
    first_loss = None

    def withdraw(page):
        nonlocal first_loss
        base = START + ((page - START) // 2) * 2
        if base in live:
            if first_loss is None:
                first_loss = step
            live.remove(base)

    def erase(key):
        page, mask = cache.pop(key)
        require(occupied[page] & mask == mask, "Bad cache history")
        occupied[page] ^= mask
        return page

    def place(key, page, mask):
        require(len(cache) < 160 and not occupied[page] & mask and
                space[page] & mask == mask, "Overlapping cache entry")
        withdraw(page)
        cache[key] = page, mask
        occupied[page] |= mask

    def reserve(key, count, page):
        avail = space[page] & ~occupied[page]
        if avail.bit_count() < count:
            return False
        mask = (1 << count) - 1
        for _ in range(17 - count):
            if avail & mask == mask:
                place(key, page, mask)
                return True
            mask <<= 1
        return False

    def put(key, count, pos):
        if key in cache:
            cache.move_to_end(key)
            return pos
        if len(cache) == 160:
            erase(next(iter(cache)))
        while pos < len(pages):
            if reserve(key, count, pages[pos]):
                return pos
            pos += 1
        while cache:
            page = erase(next(iter(cache)))
            if reserve(key, count, page):
                return pos
        stats["failed_insertions"] += 1
        return pos

    for index, (field, step, primary, offset, size, hit) in enumerate(calls):
        while cursor < len(changes) and changes[cursor][0] <= field:
            space = changes[cursor][1].copy()
            cursor += 1
            if mode == "staged":
                for p in range(1014, 1017):
                    require(space.pop(p, 0) == FULL, "Scratch area claimed")
            for base in tuple(live):
                if space.get(base) != FULL or space.get(base+1) != FULL:
                    withdraw(base)
                elif mode != "reclaim":
                    del space[base], space[base+1]
            pages = sorted(space, reverse=True)
            for key, (page, mask) in list(cache.items()):
                if space.get(page, 0) & mask != mask:
                    erase(key)
        if not index and warm:
            for key, (at, end) in reversed(initial.items()):
                page = POOL[at >> 4] if at < 0x3000 else ARENA + ((at - 0x3000) >> 4)
                mask = ((1 << (end - at)) - 1) << (at & 15)
                if space.get(page, 0) & mask == mask and not occupied[page] & mask:
                    place(key, page, mask)
        timed = field >= begin
        parts = range(primary, primary + 1 + (offset + size - 1) // 2048)
        if timed:
            stats["observed_misses"] += not hit
        if len(parts) == 1 and table.get(primary) in live:
            if timed:
                stats["preload_requests"] += 1
                stats["preload_bytes"] += size
                stats["observed_misses_covered"] += not hit
            continue
        if all(key in cache for key in parts):
            for key in parts:
                cache.move_to_end(key)
            continue
        if timed:
            misses.add(index)
            stats["late_misses"] += step >= 3000
        if len(parts) == 1 and primary in rows:
            pos = 0
            for key, count in reversed(rows[primary]):
                pos = put(key, count, pos)
        else:
            for key in parts:
                put(key, 8, 0)
    return dict(stats, misses=len(misses), blocks_left=len(live), first_loss=first_loss), misses

def experiment(record, rows, warm=True):
    stock, base = replay(record, rows, {}, "stock", warm)
    result = {"stock": stock}
    for name in ("first_use", "first_use_neighbours"):
        table = layout(name + ".txt")
        for mode in ("staged", "fixed", "reclaim"):
            stats, test = replay(record, rows, table, mode, warm)
            result[name + "_" + mode] = dict(stats, avoided=len(base-test), added=len(test-base))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("romd", type=Path, help="Original packed ROMD.BIN")
    parser.add_argument("--last", type=int, default=4000)
    parser.add_argument("--cold", action="store_true")
    args = parser.parse_args()
    data = trace(lambda f: (args.recording / f).read_bytes(), args.last)
    print(json.dumps(experiment(data, blocks(args.romd.read_bytes()), not args.cold), indent=2))
