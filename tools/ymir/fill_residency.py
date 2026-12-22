"""Classify MVC612 request edges at the 24-slot Classic fill ring.

Master write probes see the previous request word. Pair launch and
acknowledgment and reconcile them with the completed-fill counter.
Each owner covers 16 granules. An owner need not map all its granules.
"""
from collections import Counter


def cell_history(probes, entries, key=18974, slot=2):
    """Decode MVC2362 pre-instruction samples for one watched table cell.

    A store operand is only an intention. Require a subsequent sample of
    the same table and owner before reporting a confirmed replacement.
    Other slots' owners are not observed by this probe.
    """
    ops = {0x6015c14: 0x2f86, 0x601716c: 0x2f86,
           0x60178e4: 0x2311, 0x60178fe: 0x51f9}
    if not 0 <= key < 65536 or not 0 <= slot < 24:
        raise ValueError("invalid watch")
    expected = iter((e["field"], e["pr"], e["r4"], e["r5"], e["r6"], e["r7"])
                    for e in entries if e["kind"] == "fill" and 3900 < e["field"] <= 8200)
    target = 4353 + slot * 16 + key % 16
    block = key & ~15
    history = []
    last = 3900
    pending = None
    incoming = None
    for row in probes:
        f, pc, op, delay, pr, idx, cell, owner, r1, _, r3, a, n, dst, size = row
        if (not 3900 < f <= 8200 or f < last or delay or ops.get(pc) != op
                or not 0 <= idx <= 2496 or not 0 <= cell <= 4736 or (cell and not idx)
                or (owner != 65535 and (not 0 <= owner < 65536 or owner % 16))):
            raise ValueError("invalid cell sample")
        last = f
        if pending:
            if (idx, cell, owner) != pending:
                raise ValueError("unconfirmed cell store")
            pending = None
        if cell > 4352:
            source, offset = divmod(cell - 4353, 16)
            if offset != key % 16 or (source == slot and owner != block):
                raise ValueError("stale watched mapping")
        action = "done"
        if pc == 0x6015c14:
            if next(expected, None) != (f, pr, a, n, dst, size):
                raise ValueError("fill differs from entry")
            if (not 0 <= a < 1024 or n % 16 or size not in (1024, 2048, 4096)
                    or not 0 <= n <= 64 - size // 64 or not 0 <= dst <= 24 - size // 1024):
                raise ValueError("invalid transfer")
            if dst <= slot < dst + size // 1024:
                incoming = a * 64 + n + (slot - dst) * 16
            action = "fill"
        elif pc == 0x601716c:
            if (a >> 6) & 65535 != key:
                raise ValueError("wrong read key")
            action = "read"
        elif pc == 0x60178e4:
            value = r1 & 65535
            if (not idx or r3 & 0xfffffff != 0x27abf80 + idx * 128 + key % 64 * 2
                    or not 4353 <= value <= 4736 or (value - 4353) % 16 != key % 16):
                raise ValueError("invalid cell store")
            if value == target:
                if incoming != block:
                    raise ValueError("store without matching transfer")
                incoming = None
                pending = idx, target, block
                action = "replace_arena" if 0 < cell <= 4352 else "map_slot"
            else:
                action = "other_store"
        history.append((f, action, idx, cell, owner))
    if not history or pending or next(expected, None) is not None:
        raise ValueError("incomplete cell history")
    return history


def demand_blocks(probes, entries, opcodes):
    """Match MVC1439 slow reads to sampled one- or two-slot fills.

    Require an uninterrupted pair in the probe stream and a deeper stack.
    Return candidate 64-byte blocks, not a prediction of future cache hits.
    A read straddling two disc sectors can have a second, delayed
    request. Require the next slot, same stack and return site.
    """
    read, fill = 0x601716c, 0x6015c14
    expected = iter(e for e in entries if e["kind"] == "fill")
    latest = None
    continuation = None
    last = -1
    result = []
    for field, pc, op, delay, pr, sp, a, n, slot, size in probes:
        if (field < last or pc not in (read, fill) or op != opcodes.get(pc)
                or delay or sp % 4):
            raise ValueError("invalid probe")
        last = field
        split = continuation is not None
        if split:
            if pc != fill or (pr, sp, a, n, slot, size) != continuation:
                raise ValueError("invalid split continuation")
            continuation = None
        elif pc == read:
            latest = field, pr, sp, a & 0x3fffff, n
            continue
        row = next(expected, None)
        if not row or (field, pr, a, n, slot, size) != tuple(
                row[k] for k in ("field", "pr", "r4", "r5", "r6", "r7")):
            raise ValueError("fill entry mismatch")
        if split:
            continue
        if latest is None or latest[0] != field or latest[2] <= sp:
            raise ValueError("missing same-field caller")
        _, caller, _, start, width = latest
        base = a * 4096 + n * 64
        if (not 0 <= a < 1024 or n not in (0, 16, 32, 48)
                or size not in (1024, 2048) or not 1 <= width <= 64
                or not base <= start < base + size
                or not 0 <= slot <= 24 - size // 1024
                or (size == 2048 and n not in (0, 32))):
            raise ValueError("read outside fill")
        if start + width > base + size:
            if size != 1024 or n != 16 or slot >= 23:
                raise ValueError("unexpected split")
            continuation = pr, sp, a, 32, slot + 1, 1024
        result.append((field, caller, start, width, start // 64, (start + width - 1) // 64))
        latest = None
    if continuation or not result or next(expected, None) is not None:
        raise ValueError("incomplete fill probes")
    return result


def sampled_fills(entries, trace):
    """Join MVC2333 fill entries to the first sampled pending request.

    Track prior writes to each 1 KiB destination. This measures observed
    reuse distance, not ownership or whether a later bypass would be safe.
    Reset history at ring size changes. Never merge a split 2 KiB request
    with a 1 KiB request when checking the sampled address and size.
    """
    samples = {}
    edges = set()
    last = pending = None
    for row in trace:
        f = row["field"]
        if last is not None and f != last + 1:
            raise ValueError("discontinuous trace")
        request = None
        if row["ovl"] == 1 and 8192 <= row["sat_ovl_g"] < 16384:
            request = row["sat_ovl_g"], row["sat_ovl_cap"], row["sat_ovl_dst"]
            if request != pending:
                edges.add(f)
        samples[f] = row
        last, pending = f, request
    previous = {}
    written = {}
    prior_limit = last = None
    result = []
    for event in entries:
        if event["kind"] != "fill":
            continue
        f, limit = event["field"], event["limit"]
        page, granule, slot, size = (event[k] for k in ("r4", "r5", "r6", "r7"))
        if (last is not None and f <= last or f not in samples or
                limit not in (16, 24) or not 0 <= page < 1024 or
                size not in (1024, 2048, 4096) or granule % 16 or
                not 0 <= granule <= 64 - size // 64 or
                not 0 <= slot <= limit - size // 1024):
            raise ValueError("unsupported fill or field")
        if f not in edges:
            raise ValueError("not a new sampled request")
        edges.remove(f)
        row = samples[f]
        if (row["ovl"] != 1 or row["sat_ovl_g"] != 8192 + page * 3 + granule // 32 or
                row["sat_ovl_cap"] != ((granule % 32 * 64) << 16) + size or
                row["sat_ovl_dst"] != 0x27fa000 + 1024 * slot):
            raise ValueError("entry differs from pending request")
        if limit != prior_limit:
            previous.clear()
            written.clear()
        last, prior_limit = f, limit
        for offset in range(size // 1024):
            key = page * 4 + granule // 16 + offset
            before = previous.get(key)
            overwrite = written[before[1]] if before and written[before[1]] != before[0] else None
            result.append((f, key, slot + offset, before, overwrite))
        for offset in range(size // 1024):
            previous[page * 4 + granule // 16 + offset] = (f, slot + offset)
            written[slot + offset] = f
    if not result:
        raise ValueError("no observed fills")
    if any(result[0][0] <= f <= last for f in edges):
        raise ValueError("unmatched sampled fill")
    return result


def requests(lines, first, end):
    pending = None
    prev = -1
    expected = None
    for line in lines:
        row = tuple(map(int, line.split()))
        if len(row) != 98 or min(row) < 0:
            raise ValueError("invalid request sample")
        field, gf, req, sector, cap, dst, count, evicted, limit = row[:9]
        owners, table, mapping = row[9:33], row[33], row[34:]
        offset, length = divmod(cap, 65536)
        page, half = divmod(sector, 3)
        slot, rem = divmod(dst - 0x27fa000, 1024)
        if (field < prev or limit not in (16, 24) or (count >= first and limit != 24) or not 1 <= table <= 320 or rem
                or page >= 1024 or half > 1 or offset not in (0, 1024)
                or length not in (1024, 2048, 4096) or slot < 0
                or slot+length//1024 > limit or half*2048+offset+length > 4096
                or max(mapping) > 4352+24*16
                or any(o != 65535 and (o > 65520 or o % 16) for o in owners)):
            raise ValueError("unsupported ring or address")
        prev = field
        if req == 0:
            if pending or (expected is not None and count != expected):
                raise ValueError("skipped request")
            pending = row
        elif req == 2:
            if not pending or pending[3:] != row[3:]:
                raise ValueError("unpaired completion")
            expected = count+1
            yield pending
            pending = None
        else:
            raise ValueError("invalid request edge")
    if expected != end or end <= first or (pending and pending[6] != end):
        raise ValueError("final count mismatch")


def audit(lines, first, end):
    seen, events, totals = {}, [], Counter()
    calls = 0
    replaced = {}
    prior_slot = {}
    for row in requests(lines, first, end):
        field, gf, _, sector, cap, dst, count = row[:7]
        owners, mapping = row[9:33], row[34:]
        offset, length = divmod(cap, 65536)
        slot = (dst-0x27fa000)//1024
        base = sector//3*64 + sector%3*32 + offset//64
        width = length//1024
        for i, old in prior_slot.items():
            if not slot <= i < slot+width and owners[i] != old:
                raise ValueError("owner changed outside destination")
        for i in range(slot, slot+width):
            if i in prior_slot:
                victim = prior_slot[i]
                if victim not in owners:
                    replaced[victim] = (count, field)
        if count >= first:
            calls += 1
        for i in range(width):
            key = base+i*16
            start = key%64
            refs = mapping[start:start+16]
            for j, v in enumerate(refs):
                if v > 4352:
                    owner, index = divmod(v-4353, 16)
                    if owners[owner] != key or index != j:
                        raise ValueError("stale slot mapping")
            if count >= first:
                state = ("resident" if key in owners else
                         "displaced" if key in seen else "first_seen")
                age = None
                if state == "displaced":
                    if key not in replaced or replaced[key][1] < seen[key]:
                        raise ValueError("missing overwrite for prior transfer")
                    age = count - replaced[key][0]
                totals[state] += 1
                events.append(dict(field=field, gf=gf, key=key//16, state=state,
                                   prior=seen.get(key), fills_since_overwrite=age, slot=slot+i, width=width,
                                   mapped=sum(bool(x) for x in refs),
                                   stable=sum(0 < x <= 4352 for x in refs)))
            seen[key] = field
            replaced.pop(key, None)
            prior_slot[slot+i] = key
    if calls != end-first:
        raise ValueError("incomplete active interval")
    return dict(calls=calls, units=dict(totals), events=events)


