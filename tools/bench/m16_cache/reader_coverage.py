"""Attribute small demand misses to observed callers after stage and bank setup."""
from collections import Counter
import struct

from compare import requests, require, step_records
from granule_profile import requests as checked_requests
from sparse_trial import LONG

INLINE = 0x060815f4


def inline_site(pc, irq, size, address):
    """Four bytes consumed inline by this specific Trial 4 caller."""
    return pc == INLINE and not irq and size == 4 and 0 <= address <= 0x3ffffc and address % 2 == 0


def consumed(dispatches, observed, *, allow_misses_only=False):
    """Join each new hit to the checked four-byte value at the SH-2 paths' merge."""
    rows = iter(observed.splitlines())
    counts = Counter()
    for line in dispatches.splitlines()[1:]:
        r = line.split()
        require(len(r) == 8 and r[2] in (b"hit", b"miss"), "Bad dispatch")
        field, step, irq, address, size, ret, stack = map(int, r[:2]+r[3:])
        if ret != INLINE:
            continue
        require(inline_site(ret, irq, size, address), "Unexpected inline caller")
        if r[2] == b"hit":
            row = next(rows, b"").split()
            require(len(row) == 4 and int(row[0]) >= field and
                    tuple(map(int, row[1:])) == (step, address, stack), "Unverified consumption")
        if step <= 4000:
            counts[r[2].decode()] += 1
            if r[2] == b"hit" and address%64 == 62:
                counts["crossing_hits"] += 1
    require((counts["hit"] or (allow_misses_only and counts["miss"])) and
            next(rows, None) is None, "Unmatched inline trace")
    return dict(counts)


def inactive_inline(before, after, dispatches, observed, *, retained=False):
    """A separate negative control for a fight with no calls to the inline site."""
    from sparse_trial import FILL, PIECE
    require(not observed, "Unexpected inline consumption")
    rows = dispatches.splitlines()[1:]
    require(rows and all(len(r := line.split()) == 8 and r[2] in (b"hit", b"miss")
                         and int(r[6]) != INLINE for line in rows), "Unexpected inline dispatch")
    counts = []
    for data, end in (before, after):
        require(data and len(data) % 48 == 0, "Incomplete caller record")
        previous = step = count = 0
        for field, update, pc, _, _, _, _, ret, *_ in struct.iter_unpack("<12I", data):
            require(previous <= field <= end and step <= update <= 4001 and (step or update == 1)
                    and pc in (LONG, FILL, PIECE) and ret != INLINE, "Unexpected caller trace")
            previous, step = field, update
            count += 1
        if retained and counts:
            # The retained 65000 run ends before the next update starts.
            # Verify the last ordinary call and final dispatch independently.
            last = struct.unpack_from("<12I", data, len(data)-48)
            require(count == 6118 and last[:3] == (end, 4000, LONG) and
                    last[4:8] == (0, 0x32933e, 4, 0x0602e8f4) and
                    rows[-1].split() == f"{end} 4000 hit 0 2791532 4 100856596 101352348".encode().split(),
                    "Missing retained caller or dispatch")
        else:
            require(previous == end and step == 4001, "Missing terminal caller")
        counts.append(count)
    return dict(exercised=False, control_records=counts[0], trial_records=counts[1])


def source(address, size, direct, packed, lineup, catalog):
    """A read split between the two stores cannot use either alone."""
    keys = set(range(address//64, (address+size+63)//64))
    if keys <= direct:
        return "mapped"
    if keys <= packed:
        return "bank"
    outside = keys - direct - packed
    if not outside:
        return "split_stores"
    if outside <= lineup:
        return "skipped"
    if outside <= catalog:
        return "other_list"
    return "unlisted"


def caller_sites(raw, targets):
    """Look up return-site instructions only for misses with known source bytes."""
    sites = {}
    for f, step, pc, _, irq, address, size, ret, word, *_ in struct.iter_unpack("<12I", raw):
        key = f, step, address, size, ret
        if pc == LONG and key in targets:
            require(sites.setdefault(key, (irq, word >> 16)) == (irq, word >> 16),
                    "Conflicting return sites")
    return [dict(field=f, update=step-1, address=a, size=n, caller=hex(ret),
                 interrupt=bool(irq), instruction=hex(inst), source=targets[f, step, a, n, ret])
            for (f, step, a, n, ret), (irq, inst) in sorted(sites.items())]


def audit(read, tables, stage, packed):
    fields, _ = step_records(read("step.tsv"), 4000)
    checked_requests(read, 4000, before=fields[4000])
    first, begin, end = fields[0], fields[5], fields[4000]
    start = int(read("sparse85.tsv").splitlines()[0].split()[0])
    direct = set(stage).union(*(tables[i] for i in (63, 18, 38)))
    lineup = set().union(*(tables[i] for i in (63, 18, 36, 38, 40, 51)))
    catalog = set().union(*tables.values())
    consumers = set()
    for f, step, pc, sp, irq, address, size, ret, *_ in struct.iter_unpack("<12I", read("consumer84.bin")):
        if pc == LONG and not irq:
            consumers.add((f, address, size, ret))
    calls = [r for line in read("gran67.tsv").splitlines() if (r := line.split())[2] == b"fill"]
    answers = [tuple(map(int, r[:5])) for line in read("answers.tsv").splitlines()
               if int((r := line.split())[0]) >= first]
    trace = requests(read("ranks.bin"), first, 2**32)
    ranks = [(key, hit) for key, hit, active in trace if active and key[2] != 4160]
    totals, waits = Counter(), Counter()
    inline = Counter()
    targets = {}
    for call, (lo, hi, *key), (expected, hit) in zip(calls, answers, ranks, strict=True):
        require(tuple(key) == expected, "Mismatched loader and cache records")
        if hit or not begin <= lo < end:
            continue
        issued, address, size, ret = map(int, call[8:12])
        origin = int(call[3])*4096 + int(call[4])*64
        if not (0 < issued <= lo and 0 < size <= 64 and address+size <= 0x400000
                and origin <= address < origin+int(call[6])):
            kind = "unattributed"
        elif issued < start:
            kind = "before_install"
        else:
            kind = source(address, size, direct, packed, lineup, catalog)
            if kind == "bank" and inline_site(ret, 0, size, address):
                require((issued, address, size, ret) in consumers, "Missing non-IRQ caller")
                inline["requests"] += 1
                inline["wait_fields"] += hi-lo
        totals[kind] += 1
        if kind in ("bank", "mapped", "before_install"):
            targets[issued, int(call[1]), address, size, ret] = kind
        waits[kind] += hi-lo
    return dict(small_misses=sum(totals.values()), requests=dict(totals),
                wait_fields=dict(waits), inline_bank=dict(inline),
                identified_sites=caller_sites(read("consumer84.bin"), targets))
