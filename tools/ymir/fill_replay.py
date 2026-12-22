"""Replay MVC258 master slow-path reads on a static arena. Host model only.

The recorded control must match every sampled mapping and physical placement.
Larger modeled rings are abstract storage. They do not imply safe cartridge space.
"""
from collections import Counter, deque
import struct

EMPTY = 65535
BASE = 278528 // 64


class PieceFrames:
    """Two ROMD frames, oldest first. Hits never refresh the stamp.

    Supply (slot, page) pairs in load order, with no intervening resets.
    rom_pick protects the latest load so only one victim is possible.
    This models demand loads, not prefetch or interrupt races.
    """
    def __init__(self, *resident):
        self.order = deque(resident)
        self.loads = []
        if ({slot for slot, _ in resident} != set(range(len(resident))) or len(resident) > 2
                or len({p for _, p in resident}) != len(resident)
                or any(not 0 <= p < 1024 for _, p in resident)):
            raise ValueError("invalid initial piece frames")

    def hit(self, page, pointer, validate):
        slot = next((s for s, p in self.order if p == page), None)
        if validate:
            expected = None if slot is None else 0x27a7000 + slot * 4160
            observed = pointer if 0x27a7000 <= pointer < 0x27a7000 + 8320 else None
            if observed != expected:
                raise ValueError("piece pointer mismatch")
        return slot is not None

    def load(self, field, page):
        slot = len(self.order) if len(self.order) < 2 else self.order.popleft()[0]
        self.order.append((slot, page))
        self.loads.append((field, slot, page))


def _check_owners(owners, table, top, arena_units):
    for key, value in enumerate(table):
        if value > arena_units:
            slot, offset = divmod(value - arena_units - 1, 16)
            if slot >= len(owners) or owners[slot] == EMPTY or owners[slot] + offset != key:
                raise ValueError(f"mapping has no matching owner at key {key}")
        elif value > top // 64:
            raise ValueError(f"mapping beyond loaded arena at key {key}")


def _page_index(raw, tables, table):
    # A previously allocated page can be empty after eviction. Never infer
    # the next table ID by counting nonempty pages in the expanded map.
    if len(raw) != 2048:
        raise ValueError("truncated page index")
    ids = list(struct.unpack("<1024H", raw))
    if sorted(i for i in ids if i) != list(range(1, tables + 1)):
        raise ValueError("inconsistent table allocation")
    if any(not ids[k // 64] and v for k, v in enumerate(table)):
        raise ValueError("mapped page without index")
    return ids


def replay(initial, events, slots=24, lru=False, *, validate=None, piece_edges=None,
           keep=False, split_allow=None, boundary_words=(), recorded_slots=24,
           miss_reads=None, piece_reads=None, second_chance=0, resident_long=False,
           prepend=False, hot_enabled=True, frames=None, demand_events=None,
           closing=None, page_indices=None):
    """Pass an empty list for default-off DK edge fills. Record piece fallbacks.

    demand_events receives one-based event indices for misses and piece reads.
    closing checks cursor, owners, hot keys and all mappings against a second
    snapshot taken after the last fill completes, before the next read. Pass
    page_indices=(start, end) as little-endian u16 page arrays to also verify
    table allocation. Without indices, allocation counts are not checked.

    prepend models borrowing free space immediately below a loaded ring.
    Original mappings remain at their physical addresses. New slots start
    empty, then wrap into the old slots. Only valid in a static window.
    Set hot_enabled=False for captures with the 28-key lookup disabled.
    keep models MVC_FILL_KEEP for ordinary fills. Explicitly pass validate=True
    when checking a trace recorded with that runtime flag.
    split_allow supplies rompack.allow for a hypothetical two-word read
    across nonadjacent resident granules. Excludes ring and page edges.
    resident_long instead requires two distinct stable units below the
    captured allocation frontier. Models all eligible slow reads, since
    this trace cannot distinguish RDF32 from other four-byte callers.
    boundary_words are exact ROM byte offsets of cached four-byte values.
    Pass a list as miss_reads to collect (field, gf, address, size) once
    per missed read, even when it causes several physical transfers.
    piece_reads collects the exact reads falling back across page edges.
    second_chance bounds the number of recently hit slots skipped on
    single-run replacement in a full ring. Start with all flags clear.
    This is separate from the existing (field, gf, page) piece_edges list.
    Neither model changes the original mapping or assumes free storage.
    By default frame residency comes from captured pointers, which requires
    unchanged piece requests. Pass a fresh PieceFrames for a two-frame FIFO
    run with no prefetch or resets. Check its control against the loader.
    """
    if resident_long and split_allow is not None:
        raise ValueError("choose one split policy")
    if split_allow is not None and len(split_allow) != 524288:
        raise ValueError("invalid core map")
    boundary_words = frozenset(boundary_words)
    if any(not 0 <= a < 0x400000 or a % 64 != 62 or a % 4096 == 4094
           for a in boundary_words):
        raise ValueError("invalid boundary word")
    # Native captures keep the payload end fixed and move the fill base.
    # Hypothetical expansion retains the original offsets for replay.
    if recorded_slots not in (24, 32, 48):
        raise ValueError("unsupported captured ring")
    arena_units = BASE - (recorded_slots-24)*16
    hot_start = 6 + recorded_slots
    count = hot_start + 28 + 65536
    if not 0 <= second_chance <= slots or (second_chance and lru):
        raise ValueError("invalid replacement policy")
    if validate is None:
        validate = slots == recorded_slots and not lru and not keep and split_allow is None and not boundary_words
        validate = validate and not second_chance and not resident_long
    if len(initial) != count*4 or len(events) % 28:
        raise ValueError("truncated capture")
    if not events:
        raise ValueError("empty access trace")
    words = struct.unpack(f"<{count}I", initial)
    limit, cursor, top, tail, tables, state = words[:6]
    if limit != recorded_slots or cursor >= limit or slots < limit or state or tail or tables > 320 or top > arena_units*64:
        raise ValueError("unsupported starting arena")
    owners = list(words[6:hot_start]) + [EMPTY]*(slots-limit)
    # The first matching slot must have the next key physically adjacent
    # for a read that crosses the 16-byte payload boundary.
    hot = {}
    for index, key in enumerate(words[hot_start:hot_start+28]):
        hot.setdefault(key, index < 27 and words[hot_start+1+index] == key+1)
    table = list(words[hot_start+28:])
    if any(v != EMPTY and (v % 16 or v > 65520) for v in owners):
        raise ValueError("invalid starting owner")
    if max(table) > arena_units + 16*limit:
        raise ValueError("invalid mapping")
    if page_indices is not None and closing is None:
        raise ValueError("page indices require a closing snapshot")
    ids = None
    if closing is not None:
        if not validate or slots != recorded_slots or prepend:
            raise ValueError("closing check requires a validated native ring")
        if len(closing) != len(initial):
            raise ValueError("truncated closing snapshot")
        _check_owners(owners, table, top, arena_units)
        if page_indices is not None:
            before, after = page_indices
            ids = _page_index(before, tables, table)
    if prepend:
        extra = slots - limit
        if extra <= 0 or validate or top % 64:
            raise ValueError("expected positive static extension after control replay")
        new_base = arena_units - 16*extra
        # ga_top only covers logical bytes. Leave one full sector for
        # padding even if the final transfer was unaligned.
        if top + 2048 + 24*128 + 512 > new_base*64:
            raise ValueError("extension overlaps loaded data or padding")
        if any(top//64 < v <= arena_units for v in table):
            raise ValueError("mapping beyond allocation frontier")
        # Tail tables grow down from the old arena end, exactly where
        # the new slots would be. Bound all distinct requested pages as
        # potential new tables, even if some were already indexed.
        pages = {(addr >> 12) & 1023 for _, _, access, addr, *_ in
                 struct.iter_unpack("<7I", events) if access}
        if tables + len(pages) > 320:
            raise ValueError("cannot exclude tail table collision")
        owners = [EMPTY]*extra + owners[:limit]
        cursor = 0
        arena_units = new_base
    age = [0]*slots
    recent = bytearray(slots)
    pending = deque()
    totals = Counter()
    fills = []
    previous = -1
    for at, (field, gf, access, addr, size, pp, mapping) in enumerate(struct.iter_unpack("<7I", events), 1):
        if field < previous:
            raise ValueError("non-monotone field")
        previous = field
        if access == 0:
            if validate:
                actual = (addr, size, pp, mapping)
                if not pending or pending.popleft() != actual:
                    raise ValueError(f"unexpected fill at {field}: {actual}")
            continue
        if pending:
            raise ValueError("new access before fill completion")
        if access != 1 or not 1 <= size <= 64:
            raise ValueError(f"invalid read at {field}: {access} {size}")
        in_rom = not (addr & 0xc00000)
        addr &= 0x3fffff
        first = addr >> 6
        last = (addr + size-1) >> 6
        page = addr >> 12
        if validate:
            pair = table[first]
            if first % 64 != 63:
                pair |= table[first+1] << 16
            if pair != mapping:
                raise ValueError(f"mapping at {field} {addr:x}: {pair:x} expected {mapping:x}")
        if frames is not None:
            hit = frames.hit(page, pp, validate)
        else:
            hit = 0x27a7000 <= pp < 0x27a7000 + 2*4160
        if hit:
            totals["frame"] += 1
            continue
        value = table[first]
        if value and (first == last or last < len(table) and table[last] == value+1):
            if value > arena_units:
                age[(value-arena_units-1)//16] = at
                recent[(value-arena_units-1)//16] = 1
                if last != first:
                    age[(value-arena_units)//16] = at
                    recent[(value-arena_units)//16] = 1
            totals["ring" if value > arena_units else "arena"] += 1
            continue
        if hot_enabled and size <= 16 and addr//16 in hot and ((addr % 16)+size <= 16 or hot[addr//16]):
            totals["hot"] += 1
            continue
        if last//64 != page:
            if (piece_edges is None and piece_reads is None) or page == 1023:
                raise ValueError(f"unsupported edge at {field}")
            # gl_fill declines the read. mvc_romy uses separate piece frames
            # and leaves the granule ring unchanged.
            if piece_edges is not None:
                piece_edges.append((field, gf, page))
            if piece_reads is not None:
                piece_reads.append((field, gf, addr, size))
            if demand_events is not None:
                demand_events.append(at)
            if frames is not None:
                frames.load(field, page)
            totals["piece"] += 1
            continue
        if size == 4 and addr in boundary_words:
            totals["boundary"] += 1
            continue
        if (resident_long and in_rom and size == 4 and addr % 64 == 62
                and 0 < value <= top // 64 and 0 < table[last] <= top // 64
                and value != table[last]):
            # Adjacent units already took the normal arena path above.
            totals["resident_long"] += 1
            continue
        if (split_allow is not None and size == 4 and addr % 64 == 62
                and all(0 < table[k] <= arena_units or split_allow[8*k] & 1 for k in (first, last))):
            totals["split"] += 1
            continue
        if miss_reads is not None:
            miss_reads.append((field, gf, addr, size))
        if demand_events is not None:
            demand_events.append(at)
        if ids is not None and not ids[page]:
            if tables == 320:
                raise ValueError(f"unsupported table exhaustion at field {field}")
            tables += 1
            ids[page] = tables
        lo, hi = first//16, last//16+1
        left, right = lo & ~1, (hi+1) & ~1
        if cursor+right-left > slots or any(v != EMPTY for v in owners[cursor:cursor+right-left]):
            left, right = lo, hi
        width = right-left
        if lru and width == 1 and EMPTY not in owners:
            cursor = min(range(slots), key=age.__getitem__)
        if second_chance and width == 1 and EMPTY not in owners:
            for _ in range(second_chance):
                if not recent[cursor]:
                    break
                recent[cursor] = 0
                cursor = (cursor+1) % slots
        if cursor+width > slots:
            cursor = 0
        for j in range(width):
            slot = cursor+j
            recent[slot] = 0
            age[slot] = at
            old = owners[slot]
            base = arena_units + slot*16 + 1
            if old != EMPTY:
                for k in range(16):
                    if table[old+k] == base+k:
                        table[old+k] = 0
            run = left+j
            owners[slot] = run*16
            for k in range(16):
                touched = first <= run*16+k <= last if keep else lo <= run < hi
                if touched or not table[run*16+k]:
                    table[run*16+k] = base+k
        step = width if left%2 == 0 and width%2 == 0 else 1
        for j in range(0, width, step):
            descriptor = (page, (left+j)%4*16, cursor+j, step*1024)
            if validate:
                pending.append(descriptor)
            fills.append((field, gf, *descriptor))
        cursor = (cursor+width) % slots
        totals["miss"] += 1
    if pending:
        raise ValueError("missing fill")
    if closing is not None:
        final = struct.unpack(f"<{count}I", closing)
        if final[:4] != (limit, cursor, top, tail) or final[5]:
            raise ValueError("closing cursor or arena mismatch")
        if final[6:hot_start] != tuple(owners):
            raise ValueError("closing ring owner mismatch")
        if final[hot_start:hot_start+28] != words[hot_start:hot_start+28]:
            raise ValueError("closing hot keys changed")
        if final[hot_start+28:] != tuple(table):
            raise ValueError("closing mapping mismatch")
        if ids is not None and (final[4] != tables or _page_index(after, tables, table) != ids):
            raise ValueError("closing page index mismatch")
    return totals, fills


def transfer_fields(events, fills):
    """Join replayed demand fields to actual fill entry fields in native order.

    Use only after validated replay. A split demand can issue another transfer
    after a field boundary. Never move a transfer past another lookup or tick.
    A transfer entry is not a completion timestamp.
    """
    if len(events) % 28:
        raise ValueError("truncated event")
    result = []
    demand = None
    previous = -1
    for field, tick, access, *args in struct.iter_unpack("<7I", events):
        if field < previous:
            raise ValueError("non-monotone transfer fields")
        previous = field
        if access == 1:
            demand = field, tick
        elif access != 0 or demand is None or len(result) >= len(fills):
            raise ValueError("unexpected transfer")
        else:
            expected = fills[len(result)]
            if expected[:2] != demand or expected[1] != tick or expected[2:] != tuple(args):
                raise ValueError(f"wrong transfer or demand at field {field}")
            result.append((demand[0], field))
    if len(result) != len(fills):
        raise ValueError("missing transfer")
    return result


def demand_callers(initial, events, readers):
    """Join MVC993 slow reads to actual misses in the static 24-slot capture.

    Validate the original ring before assigning callers. Each reader record
    is sampled at mvc_rfx entry, including hits. Match by ordinal as well as
    address, since equal reads can have different owners in the same field.
    Return PR, not a guessed symbol. Check the linked or live overlay bytes
    independently before attributing a function.
    """
    demands = []
    replay(initial, events, hot_enabled=False, validate=True,
           piece_reads=[], demand_events=demands)
    if len(readers) % 48:
        raise ValueError("truncated reader trace")
    reads = ((i, e) for i, e in enumerate(struct.iter_unpack("<7I", events), 1) if e[2])
    records = struct.iter_unpack("<12I", readers)
    expected = set(demands)
    result = []
    for (i, event), record in zip(reads, records, strict=True):
        field, gf, _, raw, size, _, _ = event
        if record[:4] != (field, gf, raw, size):
            raise ValueError("misaligned reader")
        address = program_address(raw, size)
        if i not in expected:
            continue
        pr, task = record[4:6]
        op, delay = record[10:]
        if (pr < 4 or pr & 1 or op > 65535 or delay > 65535 or
                (op & 0xf0ff != 0x400b and op & 0xf000 != 0xb000)):
            raise ValueError("unverified SH-2 call site")
        result.append(dict(field=field, gf=gf, address=address, size=size, pr=pr,
                           task=task, code=struct.pack(">HH", op, delay)))
    if len(result) != len(demands):
        raise ValueError("unmatched demand")
    return result


def overlay_stamp(field, line):
    """MVC1125 NTSC observer fields start at VCNT 232."""
    if field < 0 or not 0 <= line < 263:
        raise ValueError("invalid overlay clock")
    return field * 263 + (line - 232) % 263


def overlay_access(reader, tag, observation):
    """Join one MVC993 reader to its MVC1074 tag and MVC1125 call time."""
    if len(reader) != 12 or len(tag) != 7 or len(observation) != 8:
        raise ValueError("invalid overlay record")
    field, gf, raw, width, pr = reader[:5]
    slot, group, base, length = tag[3:]
    line = observation[1]
    if (tag[:3] != (field, gf, pr) or not 0 <= slot < 12 or
            not 0 <= group < 240 or pr & 1 or not base + 4 <= pr <= base + length or
            observation != (field, line, gf, pr, slot, group, raw & 0x3fffff, width)):
        raise ValueError("overlay call identity mismatch")
    return overlay_stamp(field, line)


def active_overlay(history, when, group):
    """Require a closed load in this slot. Same-line order is unknown.

    Supply ordered (open, close, group) tuples in overlay_stamp units.
    Consume independently checked loader events including the close call.
    """
    active = previous = None
    for begin, end, loaded in history:
        if begin > end or (previous is not None and begin < previous):
            raise ValueError("invalid overlay load order")
        previous = end
        if begin <= when:
            active = end, loaded
    if active is None or active[0] >= when or active[1] != group:
        raise ValueError("unconfirmed overlay at read")
    return when - active[0]


def program_address(raw, size):
    """Ignore only the upper byte of a 68000 address. Preserve view bits."""
    address = raw & 0xffffff
    if size <= 0 or address + size > 0x400000:
        raise ValueError("read outside program view")
    return address


def screen_tails(initial, events, resident, transfers, tails):
    """Fixed slow stream with an alternate read through a packed page tail.

    For the static, hot-disabled 24-slot recipe only. Supply independently
    verified first-play frames, physical (slot, page) loads in order and
    eligible page numbers. A tail never grants a standalone next-page read.
    Check each page's original permissions, packed bytes and live base
    separately. The slow probe cannot distinguish all callers of mvc_rfx.
    """
    resident = tuple(resident)
    tails = set(tails)
    if any(type(page) is not int or not 0 <= page < 1023 for page in tails):
        raise ValueError("invalid page tail")

    def simulate(data, validate):
        frames = PieceFrames(*resident)
        pieces = []
        _, fills = replay(initial, data, hot_enabled=False, frames=frames,
                          validate=validate, piece_reads=pieces)
        return dict(pieces=pieces, fills=fills, loads=frames.loads)

    control = simulate(events, True)
    if [(slot, page) for _, slot, page in control["loads"]] != list(transfers):
        raise ValueError("piece load mismatch")
    kept = bytearray()
    removed = []
    for i, (field, gf, access, addr, n, _, _) in enumerate(struct.iter_unpack("<7I", events)):
        if not access:
            continue
        addr = program_address(addr, n)
        if n == 4 and addr % 4096 == 4094 and addr >> 12 in tails:
            removed.append((field, gf, addr, n))
        else:
            kept.extend(events[i*28:i*28+28])
    trial = simulate(kept, False) if kept else dict(pieces=[], fills=[], loads=[])
    return dict(control=control, trial=trial, removed=removed)


def screen_core(initial, events, before, after, *, hot_enabled):
    """Project additive core residency on a static, verified 24-slot trace.

    Both masks are byte censuses from 64-byte program packs. The caller must
    verify packed data, tails, page marks and runtime pointers separately.
    Only a fully covered read skips the slow path. Keep all original arena
    mappings, including any redundant copies. No estimate of elapsed time.
    """
    keys = []
    for mask in (before, after):
        if len(mask) != 524288:
            raise ValueError("invalid core census length")
        units = [v for v, in struct.iter_unpack("<Q", mask)]
        if any(v not in (0, 2**64-1) for v in units):
            raise ValueError("expected whole 64-byte granules")
        keys.append({i for i, v in enumerate(units) if v})
    old, new = keys
    if not old <= new:
        raise ValueError("core coverage shrank")

    prior, current = [], []
    _, control = replay(initial, events, hot_enabled=hot_enabled,
                        validate=True, piece_reads=prior)
    kept = bytearray()
    skipped = 0
    first = None
    for i, (field, gf, access, addr, size, _, _) in enumerate(struct.iter_unpack("<7I", events)):
        if not access:
            continue  # replay regenerates the physical transfers
        addr = program_address(addr, size)
        lo, hi = addr // 64, (addr + size - 1) // 64
        if lo in old and hi in old:
            raise ValueError("slow read already covered by control")
        if lo in new and hi in new:
            if first is None:
                first = (i, field, gf, addr, size)
            skipped += 1
        else:
            kept.extend(events[i*28:(i+1)*28])
    projected = []
    if kept:
        _, projected = replay(initial, kept, hot_enabled=hot_enabled,
                              validate=False, piece_reads=current)
    if prior != current:
        raise ValueError("piece sequence changed")
    return dict(control=control, projected=projected, first=first,
                covered_reads=skipped, extra_units=len(new-old), piece_reads=len(prior))


def screen_extension(initial, events, slots, *, hot_enabled=True):
    """Compare a static extension with verified native requests.

    Windows count original game interrupts, including a final submitted
    request if pending. Projected transfers retain their source read time.
    Set hot_enabled=False only when the runtime lookup was disabled.
    """
    if type(slots) is not int or not 24 < slots <= BASE//16+24:
        raise ValueError("invalid extended ring size")

    def stats(calls):
        by_gf = Counter(row[1] for row in calls)
        if any(b[1] < a[1] for a, b in zip(calls, calls[1:])):
            raise ValueError("game counter wrapped or reversed")
        def peak(width):
            return max((sum(by_gf[i] for i in range(g, g+width))
                        for g in by_gf), default=0)
        return dict(requests=len(calls), payload=sum(row[-1] for row in calls),
                    peak1=peak(1), peak10=peak(10), peak60=peak(60))

    before, after = [], []
    _, native = replay(initial, events, piece_reads=before, hot_enabled=hot_enabled)
    _, model = replay(initial, events, slots, prepend=True, piece_reads=after, hot_enabled=hot_enabled)
    if before != after:
        raise ValueError("piece sequence changed")
    top = struct.unpack_from("<I", initial, 8)[0]
    return dict(slots=slots, control=stats(native), projected=stats(model),
                piece_reads=len(before), extra_owner_bytes=(slots-24)*2,
                arena_margin=BASE*64-(slots-24)*1024-top-2048-24*128-512)


def project_hot_key(initial, events, index, key, *, recorded_slots=24):
    """Model one replacement in the 28-entry native table on a fixed trace.

    Keep the first key and existing adjacent payload pairs intact. Replay
    the recorded control before projecting. A changed piece-fetch sequence
    invalidates the captured frame pointers. Neither result predicts FPS.
    """
    if not 1 <= index < 28 or not 0 <= key < 0x400000 // 16:
        raise ValueError("invalid hot entry")
    edges, alternate, reads = [], [], []
    options = dict(slots=recorded_slots, recorded_slots=recorded_slots)
    _, before = replay(initial, events, piece_edges=edges, miss_reads=reads, **options)
    pos = (6 + recorded_slots)*4
    keys = struct.unpack_from("<28I", initial, pos)
    old = keys[index]
    if key in keys or old == keys[index-1]+1 or (index < 27 and keys[index+1] == old+1):
        raise ValueError("duplicate key or split adjacent payload")
    trial = bytearray(initial)
    struct.pack_into("<I", trial, pos+4*index, key)
    _, after = replay(trial, events, validate=False, piece_edges=alternate, **options)
    if alternate != edges:
        raise ValueError("piece sequence changed")
    return dict(old=old, key=key, fills_before=len(before), fills_after=len(after),
                matching_misses=sum(x//16 == key and x%16+n <= 16 for _, _, x, n in reads))


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", type=Path)
    args = parser.parse_args()
    initial = (args.route/"initial278.bin").read_bytes()
    events = (args.route/"access278.bin").read_bytes()
    for slots, lru in [(24, False), (25, False), (26, False), (28, False), (32, False), (24, True)]:
        counts, calls = replay(initial, events, slots, lru)
        print(json.dumps(dict(slots=slots, lru=lru, calls=len(calls), counts=counts,
                              payload=sum(x[-1] for x in calls))))
