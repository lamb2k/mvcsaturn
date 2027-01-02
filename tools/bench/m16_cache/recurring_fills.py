"""Choose complete gaps from cache misses repeated in distinct stage-only fights."""
from collections import Counter, defaultdict
import struct

from compare import requests, require, step_records
from granule_profile import requests as checked_requests
from partner_preload import check_origin
from stage_transfer import window


def check_training(readers):
    """Keep the three source traces separate from selection and validation."""
    import hashlib
    from compare import STEP
    # Controller offsets 35000, 8240 and 17100, in order.
    expected = ((4000, "0fed22de2167ae01fb4af5122853aa80d24bee9127b5516f18baee35c537a4ef"),
                (4000, "9fdab2f9a0d421909577e5fb6c8d530fa5bac426833edda1a6b15bc820976272"),
                (4100, "a1b6e9465314eec0f7b784495854a06d14139e6ae0f5ae3c91c062567fa4dc8d"))
    for read, (last, digest) in zip(readers, expected, strict=True):
        _, rows = step_records(read("step.tsv"), last)
        pad = STEP.index("pad")
        data = " ".join(row[pad] for row in rows).encode("ascii")
        require(hashlib.sha256(data).hexdigest() == digest, "Unexpected training input")


def gaps(address, size, packed):
    require(0 < size <= 64 and 0 <= address <= 0x400000-size, "Invalid dispatch")
    return set(range(address//64, (address+size+63)//64)) - packed


def history(read, packed, origin):
    opening = read("ram0.bin")
    require(len(opening) == 65536 and struct.unpack_from(">4H", opening, 0x40b0) ==
            (18, 36, 38, 40) and opening[0x4113] == 3, "Different selection matchup")
    fields, rows = step_records(read("step.tsv"), 4000)
    check_origin(rows, origin)
    checked_requests(read, 4000, before=fields[4000])
    _, stop, _ = window(read)
    log = read("sparse85.tsv").splitlines()
    require(log, "No dispatch trace")
    init = log[0].split()
    require(len(init) == 4 and init[2] == b"init" and stop < int(init[0]) < fields[4000],
            "Missing reader installation")
    dispatches = set()
    missing = set()
    for line in log[1:]:
        row = line.split()
        require(len(row) == 8 and row[2] in (b"hit", b"miss"), "Invalid dispatch record")
        field, step, address, size = map(int, (row[0], row[1], row[4], row[5]))
        need = gaps(address, size, packed)
        require(row[3] == b"0" and bool(need) == (row[2] == b"miss"),
                "Unexpected reader mode or dispatch result")
        if step <= 4000 and need:
            dispatches.add((field, step, address, size, int(row[6])))
            missing.update(need)

    calls = [row for line in read("gran67.tsv").splitlines()
             if (row := line.split())[2] == b"fill"]
    answers = [tuple(map(int, row[:5])) for line in read("answers.tsv").splitlines()
               if int((row := line.split())[0]) >= fields[0]]
    ranks = [(key, hit) for key, hit, active in requests(read("ranks.bin"), fields[0], 2**32)
             if active and key[2] != 4160]
    triggers = []
    for call, (lo, _, *key), (expected, hit) in zip(calls, answers, ranks, strict=True):
        require(tuple(key) == expected, "Unpaired load")
        if hit or not fields[5] <= lo < fields[4000]:
            continue
        issued, address, size = map(int, call[8:11])
        source = issued, int(call[1]), address, size, int(call[11])
        if source not in dispatches or not int(init[0]) <= issued <= lo:
            continue
        start = int(call[3])*64 + int(call[4])
        length = int(call[6])
        require(length % 64 == 0 and 0 < length <= 2048, "Invalid fill length")
        need = gaps(address, size, packed)
        if need:
            triggers.append((key[0], start, length//64, need))
    return missing, triggers


def select(histories, follow=None):
    """One vote per origin. Optionally cover later requests hidden by earlier fills."""
    votes = Counter()
    demand = defaultdict(set)
    windows = defaultdict(set)
    missing = set()
    for observed, triggers in histories:
        missing.update(observed)
        used = set()
        for sector, start, length, keys in triggers:
            require(keys and keys <= observed, "Unobserved trigger")
            used.update(keys)
            windows[sector].update(range(start, start+length))
            demand[sector].update(keys)
        votes.update(used)
    shared = {k for k in votes if votes[k] >= 2}
    chosen = set()
    for sector, keys in demand.items():
        required = keys | (windows[sector] & missing)
        if required <= shared:
            chosen.update(required)
            if follow is not None:
                chosen.update(windows[sector] & follow)
    return chosen


def training(readers, packed):
    inputs = (3948, 23000, 30200)
    return [history(read, packed, origin) for read, origin in zip(readers, inputs, strict=True)]


def extend(readers, packed):
    added = select(training(readers, packed))
    require(len(packed) == 2157 and len(added) == 9 and not added & packed,
            "Unexpected recurring-fill plan")
    return packed | added


def replacements(blocks, disposable):
    """Prefer removing the fewest speculative units, then the shortest payload."""
    options = []
    for group, mask, payload in blocks:
        keys = {group*32+i for i in range(32) if mask & (1 << i)}
        if keys and keys <= disposable:
            options.append((len(keys), len(payload), group, keys))
    return [(group, keys) for _, _, group, keys in sorted(options)]


def follow_on(readers, packed, mapped, trained, data, pack):
    from granule_budget import packed_groups, reads
    from sparse_replay import bank
    histories = training(readers, packed)
    observed, dispatched = set(), set()
    for read in readers:
        fields, _ = step_records(read("step.tsv"), 4000)
        observed.update(reads(read("gran67.tsv"), fields[-1]+1))
        for line in read("sparse85.tsv").splitlines()[1:]:
            row = line.split()
            if int(row[1]) <= 4000:
                dispatched.update(gaps(int(row[4]), int(row[5]), set()))

    added = select(histories, observed - mapped - packed)
    require(len(packed) == 2157 and len(added) == 24 and 0x5500 not in added
            and added.isdisjoint(packed | mapped),
            "Unexpected follow-on requests")
    desired = packed | added
    blocks = packed_groups(data, desired, pack)
    # Limit this experiment to one whole group. Keep all original mappings,
    # training keys and every key seen in either trace, even on a cache hit.
    disposable = packed - mapped - trained - observed - dispatched
    for group, keys in replacements(blocks, disposable):
        reduced = [b for b in blocks if b[0] != group]
        try:
            pages, used = bank(reduced, "shared")
        except ValueError as exc:
            if str(exc) != "Last payload page has no room for scratch":
                raise
            continue
        if len(pages) == 23:
            require(group == 511 and used == 83780, "Different replacement layout")
            return desired - keys
    raise ValueError("No single speculative group frees enough space")
