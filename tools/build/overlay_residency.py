"""Host capacity bounds for a witnessed set of fixed low-RAM code groups.

Use the exact link's group table, OVL.BIN and slot layout. This checks
coexistence only. It cannot authorize evicting a live or sleeping task.
"""
import struct

from overlay_layout import check_transfers, transfer_size


def region_fit(image, groups, slots, limit, required):
    """Account for primary groups and any additional low-RAM groups together.

    A group shared between fighters needs one slot. A kind-2 group may also
    live elsewhere, so require the caller to resolve its placement separately.
    """
    ids = set(required)
    if not ids or any(type(i) is not int or not 0 <= i < len(groups) for i in ids):
        raise ValueError("invalid group set")
    if any(groups[i].get("kind") != 0 for i in ids):
        raise ValueError("expected low-RAM groups only")
    region = sorted((base, cap) for cap, base, kind in slots if kind == 0)
    if not region or any(cap <= 0 or base < 0 or base + cap > end
                         for (base, cap), end in zip(region, [b for b, _ in region[1:]] + [limit])):
        raise ValueError("invalid low-RAM region")
    check_transfers(image, groups, slots, limit)
    # check_transfers already required every eligible destination to be
    # sector safe. The remaining constraint is one distinct slot per group.
    caps = sorted((cap for _, cap in region), reverse=True)
    needs = sorted((groups[i]["need"] for i in ids), reverse=True)
    sizes = [struct.unpack_from(">I", image, 12 + 8*i)[0] for i in ids]
    transfer = sum(map(transfer_size, sizes))
    budget = limit - region[0][0]
    return dict(groups=len(ids), slots=len(caps),
                fits=len(ids) <= len(caps) and all(n <= c for n, c in zip(needs, caps)),
                allocation_bytes=sum(needs), linked_bytes=sum(sizes),
                transfer_bytes=transfer, region_bytes=budget,
                transfer_excess=max(0, transfer - budget))


def split_footprints(image, groups, slots, limit):
    """Compute resident sizes and the encoded sector rounding for a fixed link.

    The allocator can keep a primary slot's entry point while lending its
    suffix to a second group. The protected prefix must cover both code
    allocation and the *actual* padded read. Never infer this from need alone.
    """
    if not groups or any(g.get("kind") not in (0, 1) or g["need"] <= 0 or
                         g["need"] % 16 for g in groups):
        raise ValueError("expected fixed, aligned group requirements")
    check_transfers(image, groups, slots, limit)
    sizes = []
    native = bytearray((len(groups)+7)//8)
    for i, group in enumerate(groups):
        need = group["need"]
        payload = struct.unpack_from(">I", image, 12 + 8*i)[0]
        size = max(need, transfer_size(payload))
        if size == need:
            native[i//8] |= 1 << (i % 8)
        elif size != transfer_size(need):
            raise ValueError("cannot encode sector rounding")
        sizes.append(size)
    return tuple(sizes), bytes(native)


def split_layout(image, groups, slots, limit, primary, tails, cart_banks, cold):
    """Derive a fixed-base split for one witnessed set of primary residents.

    Each tail is (primary slot index, bank). A bank is a tuple of one or
    two alternative groups. Use only the existing cart window. Return
    (base, bytes, bank, kind) entries in primary, tail, cart, cold order.
    Callers must still guard active contexts, prefetch and pending I/O.
    """
    sizes, _ = split_footprints(image, groups, slots, limit)
    tails = list(tails)
    count = len(primary)
    if (not count or len(slots) <= count or limit % 16 or
            any(k != int(i >= count) or b < 0 or c <= 0 or (b | c) % 16
                for i, (c, b, k) in enumerate(slots))):
        raise ValueError("invalid fixed slots")
    bases = [b for _, b, _ in slots]
    ends = bases[1:count] + [limit]
    if (any(b+c > end for (c, b, _), end in zip(slots, ends)) or
            any(b+c != bases[i+1] for i, (c, b, _) in enumerate(slots[:-1]) if i >= count)
            or bases[count] < limit):
        raise ValueError("overlapping region or noncontiguous cart")
    used = set()

    def width(bank, kind):
        if not 1 <= len(bank) <= 2:
            raise ValueError("expected one group or an exchange pair")
        for g in bank:
            if (type(g) is not int or g in used or not 0 <= g < len(groups)
                    or groups[g]["kind"] != kind):
                raise ValueError("duplicate or ineligible group")
            used.add(g)
        return max(sizes[g] for g in bank)

    required = [width((g,), 0) for g in primary]
    room = [c for c, _, _ in slots[:count]]
    if any(groups[g]["need"] > room[i] for i, g in enumerate(primary)):
        raise ValueError("primary not eligible in original slot")
    # Only the final primary may extend into padding before the code.
    room[-1] = max(room[-1], required[-1])
    lengths = []
    for slot, bank in tails:
        if type(slot) is not int or not 0 <= slot < count:
            raise ValueError("unknown tail owner")
        size = width(bank, 1)
        lengths.append(size)
        room[slot] -= size
    if any(n < req or base+n > end for base, n, req, end in zip(bases, room, required, ends)):
        raise ValueError("tail would overlap live primary or code")
    # Even groups absent from the trace must retain a legal destination.
    # A restored primary keeps its occupant, so padding borrowed at the
    # end of low RAM cannot authorize a larger allocation on its own.
    for g, group in enumerate(groups):
        if group["kind"] != 0:
            continue
        eligible = [i for i, cap in enumerate(room) if sizes[g] <= cap]
        if not eligible:
            raise ValueError(f"no split primary for group {g}")
        if any(group["need"] > slots[i][0] for i in eligible):
            raise ValueError(f"cannot restore primary for group {g}")
    result = [(bases[i], room[i], (g,), 0) for i, g in enumerate(primary)]
    for (slot, bank), size in zip(tails, lengths):
        result.append((bases[slot]+room[slot], size, tuple(bank), 1))
        room[slot] += size
    base = bases[count]
    for bank in cart_banks:
        size = width(bank, 1)
        result.append((base, size, tuple(bank), 1))
        base += size
    for size in cold:
        if type(size) is not int or size <= 0 or size % 16:
            raise ValueError("invalid cold extent")
        result.append((base, size, (), 1))
        base += size
    if base != bases[-1]+slots[-1][0]:
        raise ValueError("wrong cart span")
    return result


def split_reads(layout, groups, sizes, events):
    """Count secondary loads with the recorded low occupants and live stack.

    Each event gives (incoming group, primary residents, live groups) just
    before the incoming reference. Use None for an empty primary. Exchange
    partners share their home. Use the smallest idle cold slot if needed.
    Stop at a spill or restore, which needs a separate transfer history.
    """
    if len(sizes) != len(groups):
        raise ValueError("incomplete footprints")
    homes = {g: i for i, (_, _, bank, kind) in enumerate(layout) if kind for g in bank}
    cold = sorted((cap, i) for i, (_, cap, bank, kind) in enumerate(layout)
                  if kind and not bank)
    count = sum(kind == 0 for _, _, _, kind in layout)
    resident = [None] * len(layout)
    reads = []
    for index, (group, primary, live) in enumerate(events):
        live = set(live)
        if len(primary) != count or any(type(g) is not int or not 0 <= g < len(groups)
                                        for g in [group, *live, *primary] if g is not None):
            raise ValueError(f"invalid event at {index}")
        if group is None or None in live:
            raise ValueError(f"empty reference at {index}")
        if any(g is not None and (groups[g]["kind"] or sizes[g] > layout[i][1])
               for i, g in enumerate(primary)):
            raise ValueError(f"invalid primary at {index}")
        resident[:count] = primary
        loaded = [g for g in resident if g is not None]
        if len(loaded) != len(set(loaded)) or not live.issubset(loaded):
            raise ValueError(f"invalid live set or duplicate at {index}")
        if group in loaded:
            continue
        if not groups[group]["kind"]:
            raise ValueError(f"missing primary at {index}")
        slot = homes.get(group)
        if slot is None or resident[slot] in live:
            slot = next((i for cap, i in cold if sizes[group] <= cap and resident[i] not in live), None)
        if slot is None or sizes[group] > layout[slot][1]:
            raise ValueError(f"spill or restore at {index}")
        resident[slot] = group
        reads.append((index, group, slot))
    return reads


def phase_layout(image, groups, slots, limit, banks):
    """Pack a selected phase, reserving both allocation and whole-sector space.

    Each bank holds one of its listed groups at a time. No authority to move
    code, invalidate references, or replace the default roster layout.
    """
    banks = [tuple(b) for b in banks]
    ids = [g for b in banks for g in b]
    if any(not b for b in banks) or len(set(ids)) != len(ids):
        raise ValueError("empty or repeated bank member")
    region_fit(image, groups, slots, limit, ids)
    address = min(base for _, base, kind in slots if kind == 0)
    if address % 16:
        raise ValueError("unaligned region")
    result = {}
    for index, bank in enumerate(banks):
        space = 0
        for g in bank:
            size = struct.unpack_from(">I", image, 12 + 8*g)[0]
            space = max(space, groups[g]["need"], transfer_size(size))
        space = (space + 15) & ~15
        if address + space > limit:
            raise ValueError("phase exceeds region")
        for g in bank:
            result[g] = (index, address, space)
        address += space
    return result


def phase_reads(layout, calls, decisions, retained):
    """Replay dispatch_history output against a proposed low-RAM phase.

    Keep one group at the original first slot. Require an observed idle
    decision for each modeled read. This cannot establish safety after a
    change to dispatch timing, slot addresses or cache lifetimes.
    """
    if retained not in layout or layout[retained][0] != 0:
        raise ValueError("retained group must start the region")
    picks = {r[2]: r for r in decisions}
    if len(picks) != len(decisions):
        raise ValueError("duplicate demand serial")
    resident = {0: retained}
    reads = []
    for _, _, serial, _, group, slot in calls:
        if slot >= 4:
            if group in layout:
                raise ValueError("group outside low RAM")
            continue
        if group not in layout:
            raise ValueError("unplanned low-RAM group")
        index = layout[group][0]
        if resident.get(index) == group:
            continue
        pick = picks.get(serial)
        if pick is None or pick[4:6] != (group, slot) or any(pick[7::3]):
            raise ValueError("missing or active demand")
        if not reads and pick[6] != retained:
            raise ValueError("wrong initial slot")
        reads.append(group)
        resident[index] = group
    if not reads:
        raise ValueError("empty replay")
    return reads


class RawMirror:
    """Host model of disposable unrelocated sectors in a shared page run.

    The graphics allocator owns the pages. Feed every claim before its
    first write, even for a page released again in the same field. A hit
    still needs the normal relocation, OPX publication and cache purge.
    """

    def __init__(self, image, groups, slots, limit, selected, pages):
        check_transfers(image, groups, slots, limit)
        if (not pages or any(type(p) is not int or not 0 <= p < 1024 for p in pages)
                or any(b != a+1 for a, b in zip(pages, pages[1:]))):
            raise ValueError("expected a contiguous cartridge run")
        self.image = bytes(image)
        self.slots = slots
        self.groups = groups
        self.copies = {}
        self.ranges = {}
        end = pages[-1]+1
        for g in selected:
            if (type(g) is not int or not 0 <= g < len(groups) or
                    groups[g].get("kind") != 0 or g in self.ranges):
                raise ValueError("invalid mirror group")
            _, span = self.extent(g)
            start = end-(span+4095)//4096
            if start < pages[0]:
                raise ValueError("mirror exceeds page run")
            self.ranges[g] = range(start, end)
            end = start

    def extent(self, group):
        sector, size = struct.unpack_from(">II", self.image, 8+group*8)
        return sector*2048, transfer_size(size)

    def claim(self, page):
        if type(page) is not int or not 0 <= page < 1024:
            raise ValueError("invalid physical page")
        for g, region in self.ranges.items():
            if page in region:
                self.copies.pop(g, None)

    def claim_run(self, pool, index, count):
        """Invalidate before an allocator write, even if released in this field.

        pool_run and pool_one return indices into the sorted cartridge list,
        not physical page numbers. A multi-page run must be contiguous in both.
        """
        if (type(index) is not int or type(count) is not int or index < 0
                or count <= 0 or index + count > len(pool)):
            raise ValueError("invalid pool range")
        run = pool[index:index + count]
        if (any(type(p) is not int or not 0 <= p < 1024 for p in run)
                or any(b != a + 1 for a, b in zip(run, run[1:]))):
            raise ValueError("invalid physical run")
        for page in run:
            self.claim(page)

    def demand(self, group, slot, owned):
        """Return fresh transfer bytes, hit flag and bytes written to cart."""
        if (not 0 <= group < len(self.groups) or not 0 <= slot < len(self.slots)
                or self.groups[group].get("kind") != 0 or self.slots[slot][2] != 0
                or self.groups[group]["need"] > self.slots[slot][0]):
            raise ValueError("ineligible destination")
        owned = set(owned)
        for page in owned:
            self.claim(page)
        if group in self.copies:
            return bytearray(self.copies[group]), True, 0
        offset, span = self.extent(group)
        raw = self.image[offset:offset+span]
        if group in self.ranges and all(p not in owned for p in self.ranges[group]):
            self.copies[group] = raw
            return bytearray(raw), False, span
        return bytearray(raw), False, 0
