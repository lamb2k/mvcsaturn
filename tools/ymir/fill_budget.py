"""Screen a fixed-footprint MvC granule cache against observed loads.

The admission trace begins after boot. These bounds cover observed pack
reads only. They do not certify unobserved combinations or predict timing.
"""
import argparse
import json
from pathlib import Path
import struct

from fill_replay import BASE, replay


def budget(lines, slots, arena_address=0x27b6000):
    if not 24 <= slots <= 292 or slots % 4:
        raise ValueError("expected whole pages of four 1 KiB slots")
    capacity = BASE * 64 - (slots-24)*1024
    previous = None
    peak = 0
    seen = set()
    for line in lines:
        row = list(map(int, line.split()))
        if len(row) != 15 or (previous is not None and row[0] != previous+1):
            raise ValueError("invalid or discontinuous admit328 trace")
        previous = row[0]
        group, req, size, dst, top = row[8:13]
        if not 0 <= top <= BASE*64 or top % 64:
            raise ValueError("invalid arena high water")
        peak = max(peak, top)
        if req == 1 and 0x4000 <= group < 0x8000:
            offset = dst-arena_address
            if offset < 0 or offset % 64 or size <= 0 or offset+size > top:
                raise ValueError("invalid pack destination")
            peak = max(peak, offset+((size+2047) & ~2047))
            seen.add((group, dst, size))
    if not seen:
        raise ValueError("no pack reads observed")
    remaining = capacity - 24*128 - 512 - peak
    if remaining < 0:
        raise ValueError(f"observed pack or reserve exceeds arena by {-remaining} bytes")
    return dict(peak=peak, remaining=remaining, distinct_reads=len(seen))


def screen(route, slots):
    with (route/"admit328.tsv").open() as stream:
        result = budget(stream, slots)
    initial = (route/"initial278.bin").read_bytes()
    events = (route/"access278.bin").read_bytes()
    if len(initial) < 24:
        raise ValueError("missing initial arena")
    recorded, _, top, _, _, _ = struct.unpack_from("<6I", initial)
    if top > result["peak"]:
        raise ValueError("initial arena exceeds admission trace")
    before, after = [], []
    _, control = replay(initial, events, recorded, validate=True,
                        piece_edges=before, recorded_slots=recorded)
    rows = [tuple(map(int, line.split()))
            for line in (route/"fill277.tsv").read_text().splitlines()]
    if any(len(r) != recorded+9 or r[6] != recorded for r in rows):
        raise ValueError("fill capture slot count differs")
    actual = [r[2:6] for r in rows]
    if [r[2:] for r in control] != actual:
        raise ValueError("control placements differ")
    _, model = replay(initial, events, slots, validate=False,
                      piece_edges=after, recorded_slots=recorded)
    if before != after:
        raise ValueError("piece fallback sequence changed")
    return dict(**result, slots=slots, recorded=len(actual), modeled=len(model))


def check_arena_pair(original, control, trial, logs, payloads, program, romd):
    """Verify equal reservations and only the reported 64-byte mapping changes.

    The two private logs contain key, table index, byte offset, live entry.
    Payloads are cartridge readbacks as little-endian host words. ROMD uses
    three sectors per page. The original snapshot has no table index list,
    so this checks consistency of reported indices, not actual table addresses.
    """
    if len(program) != 4194304 or len(romd) < 1024 * 6144:
        raise ValueError("incomplete program or ROMD")
    if len(original) != 65594 * 4:
        raise ValueError("expected a 24-slot snapshot")
    words = list(struct.unpack("<65594I", original))
    slots, cursor, top, tails, tables, state = words[:6]
    if slots != 24 or cursor >= slots or tails or state or top % 64 or tables > 320:
        raise ValueError("unsupported initial arena")
    if any(top // 64 < v <= BASE or v > BASE + 24 * 16 for v in words[58:]):
        raise ValueError("invalid existing mapping")
    left, right = logs
    raw, other = payloads
    if not left or len(left) != len(right) or raw != other or len(raw) != len(left) * 64:
        raise ValueError("unequal or empty reservations")
    end = top + len(raw)
    if end + 2048 + 24 * 128 + 512 > BASE * 64:
        raise ValueError("arena reserve exceeded")
    pages, indices, changes = {}, {}, {}
    existing = {k // 64 for k, v in enumerate(words[58:]) if v}
    if len(existing) > tables:
        raise ValueError("too many mapped pages")
    for i, (a, b) in enumerate(zip(left, right)):
        key, table, offset, old = a
        if not 0 <= key < 65536 or key in changes or old or words[58 + key]:
            raise ValueError("duplicate or occupied key")
        if offset != top + 64 * i or tuple(b) != (key, table, offset, offset // 64 + 1):
            raise ValueError("unexpected placement or permission")
        page, cell = divmod(key, 64)
        if (not 1 <= table <= 320 or pages.setdefault(page, table) != table
                or indices.setdefault(table, page) != page):
            raise ValueError("inconsistent page table")
        if table > tables:
            start = 58 + page * 64
            if any(words[start:start+64]):
                raise ValueError("new table for mapped page")
        pos = page * 6144 + cell * 64
        value = program[key*64:key*64+64]
        actual = struct.pack(">16I", *struct.unpack_from("<16I", raw, i*64))
        if actual != value or romd[pos:pos+64] != value:
            raise ValueError("payload differs from program or ROMD")
        changes[key] = b[3]
    new = sorted(t for t in indices if t > tables)
    if len(existing.union(pages)) > tables + len(new):
        raise ValueError("unaccounted page table")
    if new != list(range(tables + 1, tables + 1 + len(new))):
        raise ValueError("nonconsecutive new tables")
    words[2], words[4] = end, tables + len(new)
    if struct.pack("<65594I", *words) != control:
        raise ValueError("control changed outside reservation")
    for key, value in changes.items():
        words[58 + key] = value
    if struct.pack("<65594I", *words) != trial:
        raise ValueError("trial changed outside mappings")
    return dict(bytes=len(raw), new_tables=len(new), remaining=BASE*64-end)


def optional_pack(initial, indices, keys):
    """Project gl_enter on a static 24-slot capture after optional admission.

    A skipped key still occupies its position in the payload. Preserve even
    temporary ring mappings. The caller checks payload bytes, eligibility,
    admission order, the sector transfer and later demand table growth.
    """
    from fill_replay import _check_owners, _page_index

    keys = tuple(keys)
    if (not keys or len(keys) > 65535 or
            any(type(k) is not int or not 0 <= k < 65536 for k in keys) or
            len(set(keys)) != len(keys)):
        raise ValueError("invalid pack keys")
    if len(initial) != 65594*4:
        raise ValueError("invalid snapshot size")
    words = list(struct.unpack("<65594I", initial))
    slots, cursor, top, tail, tables, state = words[:6]
    if slots != 24 or cursor >= slots or top % 64 or tail or state or tables > 320:
        raise ValueError("unsupported arena")
    header = (8 + 2*len(keys) + 63) & ~63
    size = header + 64*len(keys)
    if top + ((size+2047) & ~2047) + 24*128 + 512 > BASE*64:
        raise ValueError("arena reserve exceeded")
    table = words[58:]
    _check_owners(words[6:30], table, top, BASE)
    ids = _page_index(indices, tables, table)
    skipped = []
    for i, key in enumerate(keys):
        page = key // 64
        if not ids[page]:
            if tables >= 320:
                raise ValueError("table limit exceeded")
            tables += 1
            ids[page] = tables
        if table[key]:
            skipped.append(key)
        else:
            table[key] = (top + header)//64 + i + 1
    words[2] += size
    words[4] = tables
    return (struct.pack("<65594I", *words[:58], *table),
            struct.pack("<1024H", *ids), tuple(skipped))


def repack(initial, first_unit, old, new):
    """Predict a fixed-size optional pack replacement with no skipped keys.

    Require the same page count and a complete resident old payload.
    The caller still checks core conflicts and payload bytes. Require
    every table to have a live mapping so empty tables cannot be lost.
    """
    if len(initial) < 24:
        raise ValueError("missing initial arena")
    slots, _, top, tail, _, state = struct.unpack_from("<6I", initial)
    start = 6 + slots + 28
    if slots not in (24, 32) or len(initial) != (start + 65536)*4 or tail or state:
        raise ValueError("unsupported arena")
    if not old or len(new) != len(old) or first_unit < 1 or top % 64 or (
            first_unit+len(old)-1 > top//64 or top//64 > BASE-(slots-24)*16):
        raise ValueError("invalid payload extent")
    for keys in (old, new):
        if len(set(keys)) != len(keys) or min(keys) < 0 or max(keys) >= 65536:
            raise ValueError("invalid keys")
    if len({k//64 for k in old}) != len({k//64 for k in new}):
        raise ValueError("page count changed")
    table = list(struct.unpack_from("<65536I", initial, start*4))
    pages = {k//64 for k, value in enumerate(table) if value}
    if len(pages) != struct.unpack_from("<I", initial, 16)[0]:
        raise ValueError("cannot infer empty page tables")
    for unit, key in enumerate(old, first_unit):
        if table[key] != unit:
            raise ValueError("old payload not resident in order")
        table[key] = 0
    if any(first_unit <= v < first_unit+len(old) for v in table):
        raise ValueError("aliased payload")
    for unit, key in enumerate(new, first_unit):
        if table[key]:
            raise ValueError("new key already mapped")
        table[key] = unit
    total = len({k//64 for k, value in enumerate(table) if value})
    if total > 320:
        raise ValueError("table limit exceeded")
    result = bytearray(initial)
    struct.pack_into("<I", result, 16, total)
    struct.pack_into("<65536I", result, start*4, *table)
    return bytes(result)


def insert_before(initial, key, anchor, first_unit, header_growth):
    """Model inserting one 64-byte key immediately before an existing key.

    first_unit is the one-based old payload start. header_growth is bytes.

    Never move the fill ring or create a new page table.
    """
    if len(initial) < 24:
        raise ValueError("missing initial arena")
    slots, _, top, tail, _, state = struct.unpack_from("<6I", initial)
    start = 6 + slots + 28
    if slots not in (24, 32) or len(initial) != (start + 65536)*4 or tail or state:
        raise ValueError("unsupported arena")
    limit = BASE - (slots-24)*16
    if header_growth not in (0, 64) or top % 64 or top+header_growth+64 > limit*64:
        raise ValueError("unsupported growth or insufficient space")
    if not 0 <= key < anchor < 65536 or key//64 != anchor//64:
        raise ValueError("expected same-page insertion")
    table = list(struct.unpack_from("<65536I", initial, start*4))
    pivot = table[anchor]
    if table[key] or not 0 < first_unit <= pivot <= top//64 or table.count(pivot) != 1:
        raise ValueError("missing, aliased or occupied slot")
    for i, value in enumerate(table):
        if top//64 < value <= limit:
            raise ValueError("resident mapping past arena top")
        if first_unit <= value <= limit:
            table[i] += header_growth//64
        if pivot <= value <= limit:
            table[i] += 1
    table[key] = pivot + header_growth//64
    result = bytearray(initial)
    struct.pack_into("<I", result, 8, top+64+header_growth)
    struct.pack_into("<65536I", result, start*4, *table)
    return bytes(result)


def hot_payload(keys, program, *, first):
    """Build the 28-entry data and key table for a fixed hot_read image.

    The compiler may specialize the first comparison. Require the key
    from the linked control even if every payload byte will be rebuilt.
    """
    keys = tuple(keys)
    if len(program) != 0x400000:
        raise ValueError("expected 4 MiB program")
    if len(keys) != 28 or len(set(keys)) != 28 or keys[0] != first:
        raise ValueError("expected 28 unique keys with fixed first entry")
    if any(type(k) is not int or not 0 <= k < 262144 for k in keys):
        raise ValueError("key outside program")
    data = b"".join(program[k*16:k*16+16] for k in keys)
    return data + struct.pack(">28I", *keys)


def check_hot_payload(blob, program, *, first):
    """Verify every read accepted by hot_read, including two-slot spans."""
    if len(blob) != 560:
        raise ValueError("wrong table size")
    keys = struct.unpack_from(">28I", blob, 448)
    if hot_payload(keys, program, first=first) != blob:
        raise ValueError("payload differs from program")
    count = 0
    for i, key in enumerate(keys):
        adjacent = i < 27 and keys[i+1] == key+1
        for offset in range(16):
            for size in range(1, 17 if adjacent else 17-offset):
                src, dst = key*16+offset, i*16+offset
                if blob[dst:dst+size] != program[src:src+size]:
                    raise ValueError("invalid hot read")
                count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slots", type=int)
    parser.add_argument("routes", nargs="+", type=Path)
    args = parser.parse_args()
    for path in args.routes:
        print(json.dumps(dict(route=str(path), **screen(path, args.slots))))
