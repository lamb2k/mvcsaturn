"""Plan both partner supplements on the measured stage 3 layout. Host only."""
from collections import Counter
import struct

from compare import require
from granule_budget import packed_groups, preloaded
from granule_plan import inventory, plan
from partner_preload import catalog, stage_three
from sparse_replay import bank

PAGE = 4096
POOL = 0x0273f000
CODE = 0x02750000
ARENA = 0x027b6000
START = ARENA+62*PAGE
STOP = ARENA+67*PAGE


def choose(romg, romd, trained):
    tables, _ = catalog(romg)
    original = preloaded(romg, romd)
    first, stage, _ = stage_three(romg, trained)
    require(len(trained) == 1682 and first == 36 and len(set(stage)-original) == 272,
            "Wrong training set or first partner")
    extra = (set(tables[40]) & set(tables[2])) - original - trained - set(stage)
    require(len(extra) == 517 and 0x5500 not in extra, "Wrong second partner")
    return stage, trained | extra


def frequent(histories, candidates, resident, capacity, page_limit):
    """Rank by training fills per key. Never split a known crossing read."""
    edges = set()
    counts = Counter()
    for _, samples, fills, _ in histories:
        for stream in (samples, fills):
            for address, size in stream:
                require(0 < size <= 64 and 0 <= address <= 0x400000-size, "Bad training read")
                if address % 64 + size > 64:
                    edges.add(address//64)
        counts.update(a//64 for a, _ in fills)
    scores = Counter()
    for key, count in counts.items():
        lo = hi = key
        while lo-1 in edges:
            lo -= 1
        while hi in edges:
            hi += 1
        scores[tuple(range(lo, hi+1))] += count
    available = candidates-resident
    pages = {k//64 for k in resident}
    require(len(pages) <= page_limit, "Existing mappings exceed limit")
    hot = set()
    for group, _ in sorted(scores.items(), key=lambda item: (-item[1]/len(item[0]), item[0])):
        if len(hot)+len(group) > capacity or not available.issuperset(group):
            continue
        needed = {k//64 for k in group}
        if len(pages | needed) <= page_limit:
            hot.update(group)
            pages.update(needed)
    return hot


def placement(histories, trained, resident, pinned, capacity, page_limit):
    """Reserve a complete partner remainder before ranking the remaining slots."""
    require(not pinned.intersection(resident | trained) and len(pinned) <= capacity,
            "Invalid partner reservation")
    hot = frequent(histories, trained, resident | pinned, capacity-len(pinned), page_limit)
    require(len(hot)+len(pinned) == capacity, "Could not fill all duplicate slots")
    return hot | pinned


def direct(romg, romd, trained, histories, *, mixed=False):
    """Keep the dual plan's exact union. Optionally leave partner 36 in direct slots."""
    stage, both = choose(romg, romd, trained)
    tables, _ = catalog(romg)
    earlier = [tables[i] for i in (63, 18, 38)]
    original = tables[51]
    owners, groups = inventory(earlier, original)
    resident = set(owners) | set(original)
    capacity = sum(map(len, groups))
    require(capacity == 314, "Unexpected number of direct slots")
    pinned = set(stage)-resident if mixed else set()
    hot = placement(histories, trained, resident, pinned, capacity, 294)
    keys = plan(earlier, original, [(k*64, 1, 0) for k in sorted(hot)], 294)
    packed = (both | (set(stage)-resident))-hot
    require(set(keys)-resident == hot and
            set(owners) | set(keys) | packed == resident | set(stage) | both, "Changed coverage")
    return keys, packed


def check_reservation(programs, owners, top):
    require(top == STOP-ARENA and owners[620:638] == bytes([0xfd])*18
            and programs.isdisjoint(range(620, 638)), "Lost two-partner reservation")


def verify_ownership(read, last, *, carry=False, early_eight=False, predicted=False):
    """Check the field-change stream and independent program cache samples."""
    from compare import step_records
    from evictions import ownership
    from preload_replay import POOL as pool_map, residency
    require(not early_eight or carry, "Wrong early sound experiment")
    require(not (predicted and carry), "Incompatible reader reservations")
    fields, _ = step_records(read("step.tsv"), last)
    init = read("sparse85.tsv").splitlines()[0].split()
    require(len(init) == 4 and init[2] == b"init" and 161 <= int(init[1]) <= 4000,
            "Missing installation record")
    start, end = int(init[0]), fields[4000]
    first_reserved = start+1
    update = int(init[1])-1
    require(fields[update] <= start <= fields[update+1], "Installation outside recorded update")
    try:
        read("delivery110.tsv")
    except (FileNotFoundError, KeyError):
        require(not (carry or predicted), "Missing stage delivery evidence")
    else:
        from stage_transfer import window
        # All verified layouts own exactly the same pages and arena.
        first, stop, _ = window(read, layout=None)
        require(stop < start, "Reader ran before delivery")
        # The adapter enters one field before its first d_read. The first
        # snapshot shows the ordinary stage claim, then the full reservation.
        # In the MX09 experiment the last ordinary claim is one field
        # before entry and the full reservation appears one field after.
        # With early eight-sector service the last ordinary claim is
        # sampled at entry itself. The full claim is still at first+1.
        if predicted:
            require(first == 7148, "Unexpected prediction start")
            start, first_reserved = 7009, first+1
        elif carry:
            start = first if early_eight else first-1
            first_reserved = first+1
        else:
            start, first_reserved = first+1, first+2
    mapping = read("rkpg.bin")
    require(len(mapping) == 2052 and struct.unpack_from(">I691H", mapping) == (691, *pool_map),
            "Wrong pool mapping")
    observed_before = start == int(init[0])
    changes = 0
    for field, row in residency(read("residency25.bin"), start, end):
        if field == start and start < int(init[0]):
            _, programs, owners, top = ownership(row, mapping)[0]
            require(top == (220160 if predicted else 252160) and not any(owners[620:638])
                    and programs.isdisjoint(range(620, 638)), "Busy before stage claim")
            observed_before = True
        if start < field <= end:
            require(changes or field == first_reserved, "No first reservation snapshot")
            check_reservation(*ownership(row, mapping)[0][1:])
            changes += 1
    samples = 0
    for field, programs, owners, top in ownership(read("rk.bin"), mapping):
        if predicted and start < field < first_reserved:
            require(not any(owners[620:638]) and programs.isdisjoint(range(620, 638)),
                    "Program used pending reader pages")
            continue
        if start < field <= end:
            check_reservation(programs, owners, top)
            samples += 1
    require(observed_before and changes and samples, "Missing reservation evidence")
    return dict(installed_update=update, field_changes=changes, program_samples=samples)


def layout(romd, chosen, pack):
    pages, used = bank(packed_groups(romd, chosen, pack), "shared")
    require(len(pages) == 23 and pages[-2].obj is pages[-3], "Unexpected bank shape")
    return pages, used


def addresses():
    # 17 pool pages, four arena pages, shared scratch, then one cache page.
    return list(range(POOL, CODE, PAGE)) + list(range(START, STOP-PAGE, PAGE)) + [
        STOP-2*PAGE+2048, STOP-PAGE]


def install(pages, module):
    """In-memory diagnostic image. Physical slot 17 contains code and direct lines."""
    pointers = addresses()
    require(len(pages) == len(pointers) == 23 and 0 < len(module) <= 1792
            and pages[0][:4] == b"SG\0\5" and pages[0][6:8] == b"\0\x15"
            and isinstance(pages[-2], memoryview) and len(pages[-2]) == 2048
            and pages[-2].obj is pages[-3] and not any(pages[0][8:16])
            and not any(pages[-3][2048:]) and not any(pages[-2]) and not any(pages[-1]),
            "Not a cold two-partner layout")
    raw = bytearray(23*PAGE)
    for i, page in enumerate(pages):
        if i == 21:
            continue
        require(len(page) == PAGE, "Partial page")
        slot = i if i < 17 or i == 22 else i+1
        raw[slot*PAGE:(slot+1)*PAGE] = page
    struct.pack_into(">23I", raw, 16, *pointers)
    raw[17*PAGE:17*PAGE+len(module)] = module
    return raw
