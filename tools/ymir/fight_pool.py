"""Read MVC2204 private pool snapshots, taken at the same site as resources.tsv."""
import struct


PAGE = 4096
SLOT = 684
TABLE = bytes([11, 9, 13, 15, 10, 16, 14, 7, 12, 2, 6, 3, 5, 1, 4, 0, 8, 17,
               21, 30, 31, 32, *range(40, 52), 33, *range(60, 83)])


def fight_budget(pool, files, packs, *, store=0, blocks=6):
    """Optimistic MVT6 admission bound for one simultaneous set.

    files maps MX numbers to (contiguous header pages, scatter pages).
    Model the open-time +1 page check separately from actual consumption.
    No fragmentation, transient owners, I/O deadlines or eviction simulated.
    Caller supplies every overlapping file, including any quotes or VS art.
    """
    if not 0 <= store <= 64 or not 0 < pool <= 704 or not 0 <= blocks <= 10:
        raise ValueError("invalid pool or workspace")
    order = tuple(dict.fromkeys(packs))
    if not order:
        raise ValueError("empty plan")
    free = pool - store
    failed = None
    largest = 0
    for i, number in enumerate(order):
        if number not in files:
            raise ValueError("unknown pack")
        head, data = files[number]
        if not 1 <= head <= 32 or not 0 <= data <= 256:
            raise ValueError("invalid file layout")
        extra = int(i >= blocks)
        if failed is None and (i >= 10 or free < head + data + 1):
            failed = number
        free -= head + data + extra
        largest = max(largest, head + extra)
    return dict(free=free, slots=10-len(order), largest=largest, failed=failed)


def four_pack_pressure(pool, files, stage, store, helpers):
    """Enumerate physical four-file sets, independent of legal team selection.

    Compare the overlapping stage transfer with the same set after release.
    This stresses the ordinary 18 fighter files. Check MX21 separately for
    the alternate pick and account for shared regions in actual team plans.
    """
    from itertools import combinations
    if stage not in range(10) or store <= 0:
        raise ValueError("expected a stage sprite pack and store")
    helpers = tuple(helpers)
    if len(helpers) > 2 or any(n not in range(52, 60) for n in helpers):
        raise ValueError("invalid helper plan")
    total = overlap = steady = 0
    worst = None
    for team in combinations(range(18), 4):
        plan = (*team, 30, 40 + stage, *helpers)
        after = fight_budget(pool, files, plan)
        during = fight_budget(pool, files, plan, store=store)
        total += 1
        steady += after["failed"] is not None
        overlap += during["failed"] is not None
        worst = min(worst, (after["free"], team)) if worst else (after["free"], team)
    return dict(total=total, overlap=overlap, steady=steady, worst=worst)


def resident_packs(blob, row, media, *, overrides):
    """Compare every ready MVT6 slot with verified ISO members by filename.

    The caller verifies receipts, opening choices, load_issues and the exact
    link's partner overrides. Reject any unconfigured partner region. Return
    the observed region to filename mapping, independent of slot placement.
    """
    start = 68 + SLOT * 10
    count = int.from_bytes(blob[:4], "big")
    if (len(row) != 218 or len(blob) < start or not 0 < count <= 704
            or blob[10:68] != TABLE):
        raise ValueError("pool layout")
    order, pages, owned = [], {}, {}
    pos = start
    for _ in range(count):
        if pos + 3 > len(blob):
            raise ValueError("short page table")
        page, owner = struct.unpack_from(">HB", blob, pos)
        pos += 3
        if page >= 1024 or page in pages:
            raise ValueError("invalid or duplicate physical page")
        order.append(page)
        pages[page] = None
        if 2 <= owner < 12:
            owned.setdefault(owner - 2, set()).add(page)
            pages[page] = blob[pos:pos+PAGE]
            pos += PAGE
    if pos != len(blob):
        raise ValueError("wrong pool length")

    result = {}
    for slot in range(10):
        base = 68 + SLOT * slot
        words = struct.unpack_from(">12I", blob, base)
        at = 66 + slot * 12
        if words != tuple(row[at:at+12]):
            raise ValueError("different slot snapshot")
        state, region, _, alt, wait, _, _, head, data, got, extra, index = words
        if not state:
            continue
        if (state != 2 or region >= len(TABLE) or region in result or alt or wait
                or got or not head or data > 256 or extra > 1 or index + head + extra > count):
            raise ValueError("invalid or duplicate slot")
        fmt, block = struct.unpack_from(">Ii", blob, base + 164)
        if (fmt != 1 or (extra and block != -1)
                or (not extra and (not 0 <= block < 6 or blob[4+block] != slot+1))):
            raise ValueError("decode block")
        # Header indices are logical. Data references are physical. The extra
        # decoder workspace follows the contiguous header and is not file data.
        run = order[index:index+head+extra]
        tail = struct.unpack_from(f">{data}H", blob, base + 172)
        claimed = set(run).union(tail)
        if (run[-1] >= 1024 or run != list(range(run[0], run[0]+len(run)))
                or len(claimed) != len(run)+data or claimed != owned.pop(slot, set())):
            raise ValueError("slot page ownership")
        if region in (32, 33):
            if region not in overrides:
                raise ValueError("unconfigured partner region")
            number = overrides[region]
        else:
            number = TABLE[region]
        name = f"MX{number:02}.BIN"
        pack = media.get(name, b"")
        if (len(pack) != PAGE*(head+data) or pack[:4] != b"MVT6"
                or int.from_bytes(pack[4:8], "big") != number
                or (int.from_bytes(pack[36:40], "big") + PAGE-1)//PAGE != head):
            raise ValueError(f"missing or invalid {name}")
        for i, page in enumerate((*run[:head], *tail)):
            if pages[page] != pack[i*PAGE:(i+1)*PAGE]:
                raise ValueError(f"stale {name} page {i}")
        result[region] = name
    if owned or not result:
        raise ValueError("orphan or empty pool")
    return result
