"""Measure sampled page availability in verified field-boundary captures.

The caller authenticates the streams and supplies the physical 4 KiB page
map in owner-table order. Zero at every sample does not exclude a write or
an allocation between observations.
"""
import struct


def _runs(pages):
    runs = []
    for p in sorted(pages):
        if runs and runs[-1][1] == p:
            runs[-1] = (runs[-1][0], p + 1)
        else:
            runs.append((p, p + 1))
    return runs


def read_pages(records, start, stop):
    """Union of 1024-bit, low-bit-first page masks for interval ends."""
    row = struct.Struct(">I128s")
    if not 0 <= start < stop <= 2**32 or len(records) != (stop-start)*row.size:
        raise ValueError("invalid read window length")
    seen = 0
    for expected, (field, mask) in enumerate(row.iter_unpack(records), start):
        if field != expected:
            raise ValueError("read field mismatch")
        seen |= int.from_bytes(mask, "little")
    return {p for p in range(1024) if seen & (1 << p)}


def bus_window(samples, traffic, pages, pointer, start, stop, *, exclude=(), reads=None):
    """Join consecutive samples [start, stop) to traffic ending at start+1..stop-1.

    Exclude observed owners, normal cartridge writes and, when supplied,
    normal bus reads. No inference about cache hits or future use.
    """
    pages = tuple(pages)
    reserved = set(exclude)
    summary = owner_window([samples], pages, pointer, start, stop, exclude=reserved)
    record = struct.Struct(f">III{len(pages)}s")
    snapshots = record.iter_unpack(samples)
    field, _, _, initial = next(snapshots)
    writes = {}

    def joined():
        events = bus_intervals(traffic, start+1, stop, table_size=len(pages))
        for (end, ops, hits), (f, _, _, owners) in zip(events, snapshots, strict=True):
            if f != end:
                raise ValueError("owner and bus fields disagree")
            for p, n in hits.items():
                writes[p] = writes.get(p, 0) + n
            yield end, owners, ops

    detail = reconcile_stores((field, initial), pages, joined())
    common = set(detail.pop("never_observed_owned")) - reserved
    readers = read_pages(reads, start+1, stop) if reads is not None else None
    runs = _runs(common - writes.keys() - (readers or set()))
    return dict(boundaries=summary, owners=detail, writes=sum(writes.values()),
                read_pages=None if readers is None else len(readers),
                read_unowned=None if readers is None else sorted(common & readers),
                written_unowned=sorted(common.intersection(writes)),
                runs=runs, longest=max((b-a for a, b in runs), default=0))


def bus_intervals(data, start, stop, *, table_size=692):
    """Yield field, ordered owner stores and sparse physical write counts.

    Fields identify interval ends. Consume the whole iterator to check EOF.
    All words are big-endian uint32. A header counts store triples and
    page/count pairs. An empty interval still has a header.
    """
    if not 0 <= start < stop <= 2**32 or not 1 <= table_size <= 1024:
        raise ValueError("invalid bus window")
    offset = 0

    def take(fmt):
        nonlocal offset
        if offset + fmt.size > len(data):
            raise ValueError("truncated bus record")
        row = fmt.unpack_from(data, offset)
        offset += fmt.size
        return row

    triple, pair = struct.Struct(">III"), struct.Struct(">II")
    for expected in range(start, stop):
        field, stores, pages = take(triple)
        if field != expected or stores > 65535 or pages > 1024:
            raise ValueError("invalid bus header")
        writes = []
        for _ in range(stores):
            index, width, value = take(triple)
            if (width not in (1, 2, 4) or index % width or index+width > table_size
                    or value >= 1 << (8*width)):
                raise ValueError("invalid owner bus store")
            writes.append((index, value.to_bytes(width, "big")))
        hits = {}
        prior = -1
        for _ in range(pages):
            page, count = take(pair)
            if not prior < page < 1024 or not count:
                raise ValueError("invalid cartridge write count")
            hits[page] = count
            prior = page
        yield field, writes, hits
    if offset != len(data):
        raise ValueError("extra bus data")


def reconcile_stores(initial, pages, intervals):
    """Compare ordered owner-table observations with adjacent field samples.

    initial is (field, owners). Each interval gives the ending field, its
    owners, and a sequence of (logical byte offset, big-endian bytes).
    The caller verifies coverage and ordering across writers. Matching the
    endpoints cannot establish that an instruction actually wrote memory.
    """
    pages = tuple(pages)
    field, previous = initial
    if (not pages or len(pages) != len(set(pages)) or
            any(type(p) is not int or not 0 <= p < 1024 for p in pages) or
            type(field) is not int or field < 0 or not isinstance(previous, bytes)
            or len(previous) != len(pages)):
        raise ValueError("invalid initial owner map")
    start = field
    changes = same = stores = net = 0
    reclaimed = set()
    transient = set()
    occupied = {p for p, owner in zip(pages, previous) if owner}
    for end, owners, writes in intervals:
        if type(end) is not int or end != field+1:
            raise ValueError("nonconsecutive owner interval")
        if not isinstance(owners, bytes) or len(owners) != len(pages):
            raise ValueError("invalid ending owner map")
        state = bytearray(previous)
        touched = set()
        for offset, data in writes:
            if (type(offset) is not int or not isinstance(data, bytes)
                    or len(data) not in (1, 2, 4) or not 0 <= offset <= len(pages)-len(data)):
                raise ValueError("invalid owner store")
            stores += 1
            for i, value in enumerate(data, offset):
                if value == state[i]:
                    same += 1
                else:
                    changes += 1
                    touched.add(i)
                    if not value and previous[i] == owners[i] != 0:
                        reclaimed.add(pages[i])
                if value:
                    occupied.add(pages[i])
                    if previous[i] == owners[i] == 0:
                        transient.add(pages[i])
                state[i] = value
        if state != owners:
            raise ValueError(f"unexplained owner state at field {end}")
        net += sum(previous[i] != owners[i] for i in touched)
        field, previous = end, owners
    if field == start:
        raise ValueError("missing owner intervals")
    return dict(intervals=field-start, stores=stores, changed_bytes=changes,
                unchanged_bytes=same, endpoint_changes=net, hidden_changes=changes-net,
                reclaimed_pages=sorted(reclaimed), transient_pages=sorted(transient),
                never_observed_owned=sorted(set(pages)-occupied))


def paired_window(opening, continuous, restored, pages, pointer, start, cut, stop,
                  *, exclude=()):
    """The cut field is in the opening. Replay must cover the entire suffix."""
    pages = tuple(pages)
    stride = 12 + len(pages)
    if not start <= cut < stop-1 or len(opening) != (cut+1-start)*stride:
        raise ValueError("wrong checkpoint boundary")
    if len(continuous) != (stop-cut-1)*stride or len(restored) != len(continuous):
        raise ValueError("wrong replay length")
    if continuous != restored:
        for offset in range(0, len(continuous), stride):
            if continuous[offset:offset+stride] != restored[offset:offset+stride]:
                raise ValueError(f"restore differs at field {cut+1+offset//stride}")
        raise ValueError("restore comparison failed")
    return owner_window([opening, continuous], pages, pointer, start, stop,
                        exclude=exclude)


def owner_window(chunks, pages, pointer, start, stop, *, exclude=()):
    """Read exactly [start, stop) from consecutive big-endian binary chunks."""
    pages = tuple(pages)
    excluded = set(exclude)
    if (not pages or any(type(p) is not int or not 0 <= p < 1024 for p in pages)
            or len(set(pages)) != len(pages) or not excluded.issubset(pages)):
        raise ValueError("invalid physical pages")
    if not 0 <= start < stop <= 2**32:
        raise ValueError("invalid field window")
    record = struct.Struct(f">III{len(pages)}s")
    expected = start
    prior = None
    changes = 0
    minimum = len(pages)
    common = set(pages) - excluded
    for chunk in chunks:
        if len(chunk) % record.size:
            raise ValueError("partial owner sample")
        for field, count, address, owners in record.iter_unpack(chunk):
            if field != expected or field >= stop:
                raise ValueError(f"unexpected field {field}, expected {expected}")
            if count != len(pages) or address != pointer:
                raise ValueError(f"unexpected pool header at {field}")
            expected += 1
            if owners == prior:
                continue
            changes += int(prior is not None)
            prior = owners
            free = {p for p, owner in zip(pages, owners) if owner == 0} - excluded
            minimum = min(minimum, len(free))
            common.intersection_update(free)
    if expected != stop:
        raise ValueError(f"missing owner sample at {expected}")
    runs = _runs(common)
    return dict(samples=stop-start, changes=changes, minimum_free=minimum,
                common_free=len(common), runs=runs,
                longest=max((b-a for a, b in runs), default=0))
