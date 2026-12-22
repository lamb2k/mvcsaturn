"""Screen additional stage granules and lookup keys against a frozen read stream.

Only screen_repack relocates entries within a pack and its verified suffix.
Timing, input, IRQ and ROM table allocation are not simulated. Check actual
pack order, spare space, page counts and all other routes separately.
"""
import struct
from typing import NamedTuple
from fill_replay import BASE, replay


def missing_units(captures, allow, *, base_units):
    """Return sorted 64-byte keys missing from every starting map and core.

    Use only validated misses from the given match. A later miss can hit
    a key initially held in the eviction ring. Exclude those too, since
    overwriting a ring mapping would invalidate the fixed replay. Supply
    the union of base pack keys separately, since a key can be evicted
    before the first sample. Screen the result on every trace.
    """
    if len(allow) != 524288:
        raise ValueError("invalid core map")
    candidates = set()
    mapped = set(base_units)
    if any(type(k) is not int or not 0 <= k < 65536 for k in mapped):
        raise ValueError("invalid base key")
    seen = False
    for initial, events in captures:
        reads = []
        replay(initial, events, miss_reads=reads, piece_edges=[])
        table = struct.unpack_from("<65536I", initial, 58*4)
        mapped.update(k for k, value in enumerate(table) if value)
        for _, _, addr, size in reads:
            candidates.update(range(addr//64, (addr+size-1)//64+1))
        seen = True
    if not seen:
        raise ValueError("no captured reads")
    return sorted(k for k in candidates - mapped if not allow[k*8] & 1)


def _pack_keys(blob, program):
    if len(blob) < 8:
        raise ValueError("truncated pack")
    count, reserved, offset = struct.unpack_from(">HHI", blob)
    if (not count or reserved or offset != (8+2*count+63)//64*64
            or len(blob) != offset+64*count or any(blob[8+2*count:offset])):
        raise ValueError("invalid pack header")
    ids = struct.unpack_from(f">{count}H", blob, 8)
    if any(a >= b for a, b in zip(ids, ids[1:])):
        raise ValueError("unordered or duplicate granules")
    for i, k in enumerate(ids):
        pos = offset + 64*i
        if blob[pos:pos+64] != program[64*k:64*(k+1)]:
            raise ValueError("wrong program bytes")
    return set(ids)


def verify_repack(before, after, program, additions):
    """Check a sorted stage expansion within the same disc extent.

    Inputs exclude sector padding. The caller must check directory offsets,
    unused sector bytes, actual arena room and runtime lookup tables.
    """
    if len(program) != 4194304:
        raise ValueError("invalid program size")

    old, new = _pack_keys(before, program), _pack_keys(after, program)
    extra = tuple(additions)
    if (not extra or any(type(k) is not int or not 0 <= k < 65536 for k in extra)
            or len(extra) != len(set(extra)) or not old <= new or new-old != set(extra)):
        raise ValueError("unexpected granule changes")
    sectors = (len(before)+2047)//2048
    if len(after) > sectors*2048:
        raise ValueError("stage extent exceeded")
    pages = {k//64 for k in new} - {k//64 for k in old}
    return dict(units=len(extra), sectors=sectors, growth=len(after)-len(before),
                extra_tables_bound=len(pages))


def screen_repack(initial, events, before, after, program, additions, allow, *,
                  recorded_slots, hot_enabled, following=()):
    """Project a verified pack on a frozen, quiescent capture.

    Preserve ring overrides and earlier pack aliases. Reject a masked
    control that changes any transfer, including page-edge fallbacks.
    Pass all following packs in their exact load order, without padding.
    Verify the order and contiguity against the loader independently.
    """
    additions = tuple(additions)
    budget = verify_repack(before, after, program, additions)
    opts = dict(slots=recorded_slots, recorded_slots=recorded_slots,
                hot_enabled=hot_enabled)
    edges = []
    _, control = replay(initial, events, **opts, validate=True, piece_reads=edges)
    if len(allow) != 524288:
        raise ValueError("invalid core map")
    start = 6 + recorded_slots + 28
    fmt = f"<{start+65536}I"
    words = list(struct.unpack(fmt, initial))
    following = tuple(following)
    base = words[2] - len(before) - sum(map(len, following))
    arena = BASE - 16*(recorded_slots-24)
    if base < 0 or base % 64 or base + budget["sectors"]*2048 > arena*64:
        raise ValueError("invalid stage extent")
    if words[2] + budget["growth"] > arena*64:
        raise ValueError("suffix exceeds arena")
    if words[4] + budget["extra_tables_bound"] > 320:
        raise ValueError("insufficient table space")
    words[2] += budget["growth"]

    def offsets(blob, origin=base):
        n, _, header = struct.unpack_from(">HHI", blob)
        ids = struct.unpack_from(f">{n}H", blob, 8)
        return {k: (origin+header)//64+1+i for i, k in enumerate(ids)}

    old, new = offsets(before), offsets(after)
    suffix = {}
    origin = base + len(before)
    for blob in following:
        _pack_keys(blob, program)
        if origin + ((len(blob)+2047)//2048)*2048 + budget["growth"] > arena*64:
            raise ValueError("suffix transfer exceeds arena")
        for key, pos in offsets(blob, origin).items():
            if key in additions:
                raise ValueError("addition overlaps following pack")
            suffix[pos] = key
        origin += len(blob)
    matched = 0
    for k, v in enumerate(words[start:]):
        if v in suffix and suffix[v] == k:
            words[start+k] += budget["growth"]//64
            continue
        if base//64 < v <= arena:
            if old.get(k) != v:
                raise ValueError("inconsistent final pack mapping")
            words[start+k] = new[k]
            matched += 1
    if not matched:
        raise ValueError("no final pack mappings")
    for k in additions:
        if words[start+k] or allow[8*k] & 1:
            raise ValueError("existing key")

    def run():
        fallback = []
        _, calls = replay(struct.pack(fmt, *words), events, **opts,
                          validate=False, piece_reads=fallback)
        if fallback != edges:
            raise ValueError("changed piece reads")
        return calls

    if run() != control:
        raise ValueError("masked transfer mismatch")
    for k in additions:
        words[start+k] = new[k]
    return control, run()


def verify_append(before, after, blob, program):
    """Verify a 24-slot observer's pack and complete initial mapping delta.

    An empty page may already have an allocated table. Only bound the
    number of new tables. This check cannot verify disc delivery time.
    """
    if len(blob) < 8 or len(program) != 4194304:
        raise ValueError("invalid pack or program size")
    count, reserved, offset = struct.unpack_from(">HHI", blob)
    if (not count or reserved or offset != (8+2*count+63)//64*64
            or len(blob) != offset+64*count or any(blob[8+2*count:offset])):
        raise ValueError("invalid pack header")
    if len(before) != 65594*4 or len(after) != len(before):
        raise ValueError("invalid snapshot size")
    expected = list(struct.unpack("<65594I", before))
    slots, cursor, top, tail, tables, state = expected[:6]
    if (slots != 24 or cursor >= slots or tail or state or top % 64
            or top + (len(blob)+2047)//2048*2048 + 3584 > BASE*64):
        raise ValueError("invalid arena or reserve")
    pages = set()
    for i, key in enumerate(struct.unpack_from(f">{count}H", blob, 8)):
        if expected[58+key]:
            raise ValueError("occupied or duplicate key")
        start = offset+64*i
        if blob[start:start+64] != program[64*key:64*(key+1)]:
            raise ValueError("wrong program bytes")
        base = 58 + key//64*64
        if not any(expected[base:base+64]):
            pages.add(key//64)
        expected[58+key] = (top+start)//64+1
    new_tables = struct.unpack_from("<I", after, 16)[0]
    if not tables <= new_tables <= min(320, tables+len(pages)):
        raise ValueError("invalid table count")
    expected[2] += len(blob)
    expected[4] = new_tables
    if struct.pack("<65594I", *expected) != after:
        raise ValueError("unexpected mapping or state change")
    return dict(units=count, new_tables=new_tables-tables, top=expected[2])



class _Layout(NamedTuple):
    hot: int
    table: int
    fmt: str
    capacity: int


def _layout(slots):
    if slots not in (24, 32, 48):
        raise ValueError("unsupported captured ring")
    hot = 6 + slots
    table = hot + 28
    return _Layout(hot, table, f"<{table+65536}I", BASE*64-(slots-24)*1024)


def screen(initial, events, units, replacements, start, end, spare=3584, *,
           separate_pack=False, trial_misses=None,
           recorded_words=(), trial_words=None, recorded_slots=24, hot_enabled=True):
    """A separate pack includes a padded key header and rounds storage to sectors.

    recorded_words are the active boundary offsets in the capture. By
    default keep those offsets in the trial. Pass trial_words=() to disable.
    Allow whole-page fallbacks only if the observed sequence is preserved.
    The number of pages without mappings bounds extra table demand from above.
    """
    if start >= end or spare < 0:
        raise ValueError("invalid window or reserve")
    layout = _layout(recorded_slots)
    opts = dict(recorded_slots=recorded_slots, slots=recorded_slots, hot_enabled=hot_enabled)
    if replacements and not hot_enabled:
        raise ValueError("lookup disabled")
    before, after = [], []
    recorded_words = tuple(recorded_words)
    if trial_words is None:
        trial_words = recorded_words
    _, baseline = replay(initial, events, piece_reads=before, **opts, validate=True,
                         boundary_words=recorded_words)
    data = list(struct.unpack(layout.fmt, initial))
    top = data[2]
    header = ((8 + 2*len(units) + 63)//64)*64 if separate_pack else 0
    size = header + len(units)*64
    charge = ((size + 2047)//2048)*2048 if separate_pack else size
    if top % 64 or top + charge + spare > layout.capacity:
        raise ValueError("arena headroom")
    pages = set()
    for i, unit in enumerate(units):
        if not 0 <= unit < 65536 or data[layout.table+unit]:
            raise ValueError("invalid or already mapped granule")
        page = unit//64
        base = layout.table + page*64
        if not any(data[base:base+64]):
            pages.add(page)
        data[layout.table+unit] = (top+header)//64+i+1
    data[2] += size
    for slot, key in replacements.items():
        if not 0 <= slot < 28 or not 0 <= key < 262144:
            raise ValueError("invalid lookup")
        data[layout.hot+slot] = key
    if len(set(data[layout.hot:layout.table])) != 28:
        raise ValueError("duplicate lookup")
    alt = struct.pack(layout.fmt, *data)
    _, trial = replay(alt, events, validate=False, piece_reads=after, **opts,
                      miss_reads=trial_misses, boundary_words=trial_words)
    if before != after:
        raise ValueError("piece fallback changed, frame assumptions invalid")
    def describe(calls):
        window = [r for r in calls if start <= r[0] < end]
        return dict(total=len(calls), window=len(window), bytes=sum(r[-1] for r in calls))
    return dict(control=describe(baseline), trial=describe(trial),
                same_prefix=[r for r in baseline if r[0] < start] ==
                            [r for r in trial if r[0] < start],
                free_after_reserve=layout.capacity-top-charge-spare,
                extra_tables_bound=len(pages), piece_calls=len(before),
                payload_bytes=size, charged_bytes=charge)


def expand_units(captures, allow, *, base_units, start, end, max_sectors,
                 recorded_words=(), trial_words=None, spare_tables=64,
                 recorded_slots=24, hot_enabled=True):
    """Find additional reads exposed by eliminating earlier bulk fills.

    Model one shared supplemental pack. Stop on a stable key set or reject
    the expansion if it crosses a budget. Remaining fills can still require
    already-owned units or noncontiguous data. Recheck on independent traces.
    """
    return expand_windows(((initial, events, start, end) for initial, events in captures),
                          allow, base_units=base_units, max_sectors=max_sectors,
                          recorded_words=recorded_words, trial_words=trial_words,
                          spare_tables=spare_tables, recorded_slots=recorded_slots,
                          hot_enabled=hot_enabled)


def expand_windows(captures, allow, *, base_units, max_sectors,
                   recorded_words=(), trial_words=None, spare_tables=64,
                   recorded_slots=24, hot_enabled=True):
    """Find one supplemental pack for stalls at different fields per trace.

    Each capture is (initial, events, start, end). Select [start, end)
    only on that capture. Replay the complete trace for ring history and
    charge the union against every arena, including unchanged controls.
    """
    layout = _layout(recorded_slots)
    traces = list(captures)
    recorded_words = tuple(recorded_words)
    trial_words = recorded_words if trial_words is None else tuple(trial_words)
    if type(spare_tables) is not int or not 0 <= spare_tables <= 320:
        raise ValueError("invalid table reserve")
    excluded = set(base_units)
    if not traces or len(allow) != 524288 or type(max_sectors) is not int or max_sectors < 1:
        raise ValueError("invalid expansion inputs")
    if any(type(k) is not int or not 0 <= k < 65536 for k in excluded):
        raise ValueError("invalid base key")
    for initial, _, start, end in traces:
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError("invalid field window")
        if len(initial) != struct.calcsize(layout.fmt):
            raise ValueError("invalid captured arena")
        table = struct.unpack_from("<65536I", initial, layout.table*4)
        excluded.update(k for k, value in enumerate(table) if value)
    keys = set()
    while True:
        ordered = sorted(keys)
        for initial, events, start, end in traces:
            reads = []
            result = screen(initial, events, ordered, {}, start, end,
                            separate_pack=True, trial_misses=reads,
                            recorded_words=recorded_words, trial_words=trial_words,
                            recorded_slots=recorded_slots, hot_enabled=hot_enabled)
            if result["charged_bytes"] > max_sectors * 2048:
                raise ValueError("supplemental sector budget")
            if struct.unpack_from("<I", initial, 16)[0] + result["extra_tables_bound"] > 320 - spare_tables:
                raise ValueError("supplemental table budget")
            for field, _, address, size in reads:
                if start <= field < end:
                    for k in range(address // 64, (address + size - 1) // 64 + 1):
                        if k not in excluded and not allow[k * 8] & 1:
                            keys.add(k)
        if len(keys) == len(ordered):
            return ordered
