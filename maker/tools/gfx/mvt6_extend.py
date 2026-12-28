"""Extend one private VLC2 pack from an explicitly selected list of hex sprite IDs.

Set CODEC_WORK for the existing codec tools and use the original Saturn-format
tiles.npy. Pick the destination from residency
traces. This checks a per-file budget only. Match and transition budgets still
need separate checks. No output is written until all tiles round-trip.
"""
import argparse
from pathlib import Path
import struct

import numpy as np
import mvt6_build as codec
import mvt6_vlc2 as vlc
from mvt5_to6 import bridge, segs_of, with_fill


def lengths(blob):
    offset = struct.unpack_from(">I", blob, 24)[0]
    return {lo + j: blob[offset + base + j]
            for lo, size, base in segs_of(blob) for j in range(size)}


def check_saturn_widths(blob):
    # The host reader accepts other widths. See mvt6.c's SH-2 guard.
    if blob[:4] != b"MVT6" or blob[56:60] != bytes((1, 6, 5, 6)):
        raise ValueError("unsupported Saturn VLC2 widths or layout")


def loader_pages(blob):
    """Mirror chr_step's contiguous header and scatter-page limits."""
    table, offset, used = struct.unpack_from(">III", blob, 32)
    table_size, = struct.unpack_from(">I", blob, 60)
    if table + table_size > offset:
        raise ValueError("decode table exceeds Saturn header")
    head = (offset + 4095) // 4096
    data = len(blob) // 4096 - head
    if (len(blob) % 4096 or not 0 < offset <= min(used, 0x20000)
            or used > len(blob) or not 0 <= data <= 256):
        raise ValueError("invalid Saturn page layout")
    return head, data


def extend(source, graphics, requested, max_pages, *, same_pages=False, compact=False,
           single_gap=False, compact_tables=None, fit_stream=False, trim_edges=False):
    check_saturn_widths(source)
    if graphics.shape != (0x40000, 128) or graphics.dtype != np.uint8:
        raise ValueError("expected 262144 packed 16x16 tiles")
    if not requested or min(requested) < 0 or max(requested) >= len(graphics):
        raise ValueError("missing or out-of-range sprite IDs")
    if compact_tables is not None and not compact:
        raise ValueError("compact tables require compaction")
    if trim_edges and not fit_stream:
        raise ValueError("edge trimming requires stream fit")
    if fit_stream and not (same_pages and compact):
        raise ValueError("stream fit requires compact and same pages")
    if single_gap:
        if compact or len(requested) != 1:
            raise ValueError("gap fill requires exactly one ID and no compaction")
        if sum(loader_pages(source)) > max_pages:
            raise ValueError("source exceeds page budget")
        code, = requested
        pixels = graphics[code].tobytes()
        return fill_gap(source, code, encode_existing(source, pixels), pixels)
    read = vlc.read1(source)
    tiles = {c: read(c) for c, n in lengths(source).items() if n != 1}
    for c in requested:
        data = graphics[c].tobytes()
        tile = data if any(data) else None
        if c in tiles and tiles[c] != tile:
            raise ValueError(f"would replace existing art at {c:#x}")
        tiles[c] = tile

    fid = struct.unpack_from(">I", source, 4)[0]
    clusters = struct.unpack_from(">I", source, 52)[0]
    result = encode_checked(tiles, fid, clusters, max_pages, compact=compact,
                            compact_tables=compact_tables,
                            fit=loader_pages(source) if fit_stream else None, trim_edges=trim_edges)
    if same_pages and loader_pages(result) != loader_pages(source):
        raise ValueError("Saturn page layout changed")
    return result


def stage_repair_trial(source, graphics, *, blanks, absent, others, compact_tables):
    """Private same-page stage trial for independently confirmed sprite IDs.

    Explicit blank changes require a separate allowlist. Reject stale plans
    and any other pack claiming a selected key, including as a blank.
    """
    check_saturn_widths(source)
    fid = struct.unpack_from(">I", source, 4)[0]
    if not 40 <= fid <= 49 or graphics.shape != (0x40000, 128) or graphics.dtype != np.uint8:
        raise ValueError("expected stage and Saturn sprite source")
    blanks, absent = set(blanks), set(absent)
    keys = blanks | absent
    if not blanks or blanks & absent or any(type(k) is not int or not 0 <= k < 0x40000 for k in keys):
        raise ValueError("invalid stage repair plan")
    original = lengths(source)
    if (any(original.get(k) != 0 for k in blanks) or
            any(original.get(k, 1) != 1 for k in absent)):
        raise ValueError("stale stage repair plan")
    if not others or fid in others or any(t.get(k, 1) != 1 for t in others.values() for k in keys):
        raise ValueError("missing comparison or competing claim")
    if any(not graphics[k].any() for k in keys):
        raise ValueError("expected nonblank replacement")
    read = vlc.read1(source)
    tiles = {k: read(k) for k, size in original.items() if size != 1}
    tiles.update({k: graphics[k].tobytes() for k in keys})
    pages = loader_pages(source)
    clusters = struct.unpack_from(">I", source, 52)[0]
    result = encode_checked(tiles, fid, clusters, sum(pages), compact=True,
                            compact_tables=compact_tables, fit=pages, trim_edges=True)
    if loader_pages(result) != pages:
        raise ValueError("stage page split changed")
    return result


def verify_union(candidate, required):
    """Check earlier trial packs against a combined build before writing it.

    Gaps do not claim an ID. Explicit blanks do, so a later pack must not
    replace one with a payload even if the raw graphics contain pixels.
    """
    have = lengths(candidate)
    decode = vlc.read1(candidate)
    for prior in required:
        if prior[:8] != candidate[:8]:
            raise ValueError("different pack identity")
        read = vlc.read1(prior)
        for code, size in lengths(prior).items():
            if size == 1:
                continue
            if have.get(code, 1) == 1:
                raise ValueError(f"lost coverage at {code:#x}")
            if (size == 0) != (have[code] == 0) or read(code) != decode(code):
                raise ValueError(f"changed art at {code:#x}")


def encode_existing(blob, pixels):
    """Find a shortest tile encoding under the existing SH2ZAM VLC2 tables."""
    return _tile_encoder(blob)(pixels)


def _tile_encoder(blob):
    """Share the inverted codebooks across tiles of one immutable pack."""
    check_saturn_widths(blob)
    header = struct.unpack_from(">24I", blob)
    table = blob[header[8]:header[8] + header[15]]
    dictionary = struct.unpack_from(f">{header[12]}I", blob, header[4])
    rows, symbols, _, classes, mapping = header[16:21]
    offsets = struct.unpack_from(">256h", table, mapping)
    books = {}

    def book(start, width):
        if start in books:
            return books[start]
        result = {}
        for prefix in range(1 << width):
            symbol = table[start + prefix]
            flag = table[start + (1 << width) + prefix]
            extra = (flag - 64) // 4 if flag >= 64 else 0
            if extra > 15 - width:
                raise ValueError("invalid VLC2 escape")
            for extension in range(1 << extra):
                if flag >= 64:
                    pos = start + symbol*4 + extension*2
                    value, length = table[pos:pos+2]
                else:
                    value, length = symbol, flag
                if length % 4 or not 4 <= length <= 60:
                    raise ValueError("invalid VLC2 length")
                n = length // 4
                result[value] = ((prefix | (extension << width)) & ((1 << n)-1), n)
        books[start] = result
        return result

    return lambda pixels: _shortest(pixels, book, dictionary, rows, symbols,
                                    table, classes, mapping, offsets)


def _shortest(pixels, book, dictionary, rows, symbols, table, classes, mapping, offsets):
    if len(pixels) != 128:
        raise ValueError("expected one 16x16 tile")
    halves = struct.unpack(">32I", pixels)
    paths = {0: (0, 0)}
    for row in range(16):
        options = []
        for side in range(2):
            index = row*2 + side
            value = halves[index]
            above = halves[index-2] if row else 0
            choices = {}
            if not value:
                choices[0] = []
            if row and value == above:
                choices[1] = []
            if value in dictionary and dictionary.index(value) in book(symbols, 6):
                choices[2] = [book(symbols, 6)[dictionary.index(value)]]
            left = halves[index-1] & 15 if side else 0
            literal = []
            for shift in (24, 16, 8, 0):
                context = table[classes + (((above >> shift) & 255) ^ 128)] ^ 128
                pairs = book(mapping + 256 + offsets[context + left], 6)
                byte = (value >> shift) & 255
                if byte not in pairs:
                    break
                literal.append(pairs[byte])
                left = byte & 15
            else:
                choices[3] = literal
            options.append(choices)

        following = {}
        for previous, (length, bits) in paths.items():
            for symbol, head in book(rows + previous*64, 5).items():
                state = symbol >> 2
                if state & 3 not in options[0] or state >> 2 not in options[1]:
                    continue
                n, word = length, bits
                for v, size in [head] + options[0][state & 3] + options[1][state >> 2]:
                    word |= v << n
                    n += size
                if state not in following or n < following[state][0]:
                    following[state] = n, word
        if not following:
            raise ValueError(f"unencodable row {row}")
        paths = following
    n, word = min(paths.values())
    return word.to_bytes((n + 7) // 8, "little")



def _stream_hole(occupied, bits, prefix, size):
    """Choose the smallest suitable internal hole, excluding leading gap bytes."""
    cursor = bits + prefix
    choices = []
    for start, stop in sorted(occupied):
        if start - cursor >= size:
            choices.append((start - cursor, cursor))
        cursor = max(cursor, stop)
    if not choices:
        raise ValueError("insufficient internal space")
    return min(choices)[1]


def relocate_groups(source, moves):
    """Apply (first index, old base, new base) moves from one immutable source.

    Copy through the last live entry. Ignore trailing gaps and preserve the
    decoder's eight-byte lookahead. Check all prior pixels after relocation.
    """
    check_saturn_widths(source)
    loader_pages(source)
    lens, slots, _, bits, used = struct.unpack_from(">5I", source, 24)
    count, = struct.unpack_from(">I", source, 12)
    out = bytearray(source)
    seen = set()
    for first, old, new in moves:
        if first in seen or first % 16 or not 0 <= first < count:
            raise ValueError("duplicate or invalid group")
        seen.add(first)
        slot = slots + first // 16 * 4
        if bits + struct.unpack_from(">I", source, slot)[0] != old:
            raise ValueError("stale group address")
        sizes = source[lens+first:lens+min(first+16, count)]
        last = max((i+1 for i, size in enumerate(sizes) if size > 1), default=0)
        size = sum(sizes[:last])
        if not size or new < bits or new+size+8 > used or old+size > used:
            raise ValueError("invalid group extent")
        out[new:new+size] = source[old:old+size]
        struct.pack_into(">I", out, slot, new-bits)
    result = bytes(out)
    verify_union(result, [source])
    return result


def fill_group_hole(source, graphics, codes, max_pages, *, use_tail=False):
    """Relocate a single expanded VLC2 group into an internal stream hole."""
    check_saturn_widths(source)
    if sum(loader_pages(source)) > max_pages:
        raise ValueError("expected a VLC2 pack within budget")
    lens, slots, _, bits, used = struct.unpack_from(">5I", source, 24)
    count, = struct.unpack_from(">I", source, 12)
    requested = {}
    segments = list(segs_of(source))
    for code in codes:
        indices = [base + code - lo for lo, size, base in segments if lo <= code < lo + size]
        if len(indices) != 1 or not 0 <= code < min(len(graphics), 0x40000):
            raise ValueError("expected an indexed tile")
        i = indices[0]
        if i in requested or i >= count or source[lens+i] != 1:
            raise ValueError("expected distinct gaps")
        pixels = graphics[code].tobytes()
        if len(pixels) != 128 or not any(pixels):
            raise ValueError("expected nonblank tile")
        payload = encode_existing(source, pixels)
        if not 2 <= len(payload) <= 255:
            raise ValueError("invalid encoded length")
        requested[i] = (code, payload)
    groups = {i // 16 for i in requested}
    if len(groups) != 1:
        raise ValueError("expected one group")
    target = groups.pop() * 16
    out = bytearray(source)
    occupied = []
    for first in range(0, count, 16):
        slot = slots + first // 16 * 4
        pos = bits + struct.unpack_from(">I", source, slot)[0]
        parts = []
        for i in range(first, min(first+16, count)):
            size = source[lens+i]
            if size > 1 and pos + size > used:
                raise ValueError("payload outside stream")
            if first == target:
                part = requested[i][1] if i in requested else (
                    source[pos:pos+size] if size > 1 else bytes(size))
                out[lens+i] = len(part)
                parts.append(part)
            elif size > 1:
                occupied.append((pos, pos+size))
            pos += size
        if first == target:
            live = [j for j, part in enumerate(parts) if len(part) > 1]
            prefix = sum(map(len, parts[:live[0]]))
            data = b"".join(parts[live[0]:live[-1]+1])
            entry = slot
    if use_tail:
        occupied.append((used-8, used))
    dest = _stream_hole(occupied, bits, prefix, len(data))
    struct.pack_into(">I", out, entry, dest-prefix-bits)
    out[dest:dest+len(data)] = data
    result = bytes(out)
    verify_union(result, [source])
    read = vlc.read1(result)
    for code, _ in requested.values():
        if read(code) != graphics[code].tobytes():
            raise ValueError("tile verification failed")
    return result


def fill_ordered_gaps(source, graphics, codes, max_pages):
    """Reuse space vacated by earlier moves. Order is explicit and significant."""
    if not codes or len(set(codes)) != len(codes):
        raise ValueError("expected distinct ordered codes")
    if sum(loader_pages(source)) > max_pages:
        raise ValueError("source exceeds page budget")
    result = source
    for code in codes:
        if not 0 <= code < min(len(graphics), 0x40000):
            raise ValueError("out-of-range sprite ID")
        pixels = graphics[code].tobytes()
        result = fill_gap(result, code, encode_existing(result, pixels), pixels,
                          reuse_holes=True)
    return result


def fill_gap(source, code, payload, pixels, *, reuse_holes=False):
    """Fill a single indexed gap using an existing VLC2 codebook.

    Move one 16-entry group into unused tail padding, preserving its
    offset parity when using the tail. With reuse_holes, a neighbour
    may use vacated payload bytes within the stream. Gaps still contribute
    to prefix sums. Verify every prior payload and the inserted pixels.
    """
    check_saturn_widths(source)
    if not 2 <= len(payload) <= 255 or len(pixels) != 128 or not any(pixels):
        raise ValueError("invalid tile")
    if lengths(source).get(code) != 1:
        raise ValueError("expected an indexed gap")
    loader_pages(source)
    index, = [base + code - lo for lo, size, base in segs_of(source)
              if lo <= code < lo + size]
    count, = struct.unpack_from(">I", source, 12)
    lens, groups, _, bits, used = struct.unpack_from(">5I", source, 24)
    spans = []
    tail = bits
    for first in range(0, count, 16):
        at = groups + first // 16 * 4
        offset = bits + struct.unpack_from(">I", source, at)[0]
        sizes = source[lens + first:lens + min(first + 16, count)]
        last = max((j + 1 for j, size in enumerate(sizes) if size > 1), default=0)
        if last:
            end_live = offset + sum(sizes[:last])
            start_live = offset + sum(sizes[:next(j for j, size in enumerate(sizes) if size > 1)])
            spans.append((at, offset, start_live, end_live))
            tail = max(tail, end_live)
        if first <= index < first + 16:
            entry = at
            pos = offset + sum(sizes[:index - first])
            end = offset + sum(sizes)
            suffix = payload + source[pos + 1:end]
            group = source[offset:pos] + suffix
            parity = offset & 1
    # Prefer moving the target alone. If that group is too large, move
    # the sole overlapping neighbour instead and expand the target in place.
    # Count payload bytes only, since gap prefixes can overlap other groups.
    dest = used - ((len(group) + 8 + 31) & ~31) + parity
    if dest < tail + 8 or dest + len(group) + 8 > used or any(source[dest:used]):
        hits = [(at, base, start, stop) for at, base, start, stop in spans
                if at != entry and start < pos + len(suffix) and stop > pos]
        if len(hits) != 1 or pos + len(suffix) > tail:
            raise ValueError("insufficient zero padding")
        entry, base, live, stop = hits[0]
        group = source[base:stop]
        dest = used - ((len(group) + 9 + 15) & ~15) + (base & 1)
        if dest < tail + 8 or dest + len(group) + 8 > used or any(source[dest:used]):
            if not reuse_holes:
                raise ValueError("insufficient zero padding")
            # Original groups may overlap by a byte. Never recycle a range
            # still referenced by another group or by the expanded suffix.
            occupied = [(lo, hi) for _, _, lo, hi in spans]
            occupied.append((pos, pos + len(suffix)))
            prefix = live - base
            group = source[live:stop]
            try:
                dest = _stream_hole(occupied, bits, prefix, len(group))
            except ValueError:
                # Preserve existing layouts when possible. Otherwise slide
                # the neighbour into adjacent slack. Read its old bytes from
                # immutable source and protect every other live span.
                occupied = [(lo, hi) for at, _, lo, hi in spans if at != entry]
                occupied.append((pos, pos + len(suffix)))
                dest = _stream_hole(occupied, bits, prefix, len(group))
        else:
            prefix = 0
        result = bytearray(source)
        result[pos:pos + len(suffix)] = suffix
    else:
        prefix = 0
        result = bytearray(source)
    struct.pack_into(">I", result, entry, dest - prefix - bits)
    result[lens + index] = len(payload)
    result[dest:dest + len(group)] = group
    result = bytes(result)
    if len(result) != len(source) or vlc.read1(result)(code) != pixels:
        raise ValueError("tile verification failed")
    verify_union(result, [source])
    return result


def append_segment(source, graphics, codes, max_pages, *, sparse=False):
    """Append IDs after the last range without moving existing tile payloads.

    Only for ordered streams with spare header and payload padding. Move
    the group index and VLC2 tables into spare header space. Preserve
    16-byte table alignment and the stream offset. In sparse mode start
    new segments and bridge small internal holes with absent entries.
    """
    check_saturn_widths(source)
    if sum(loader_pages(source)) > max_pages:
        raise ValueError("source exceeds page budget")
    if graphics.shape != (0x40000, 128) or graphics.dtype != np.uint8:
        raise ValueError("invalid graphics")
    h = struct.unpack_from(">24I", source)
    nseg, count, dictionary, seg, lens, groups, table, bits, used, ntile = h[2:12]
    table_size = h[15]
    group_count = (count + 15) // 16
    if (not 1 <= nseg <= 96 or not 0 < count <= 0x40000 or ntile != count
            or dictionary < 96 or dictionary + 4*h[12] > seg
            or seg + nseg*12 > lens or lens + count > groups
            or groups + 4*group_count > table or not table_size
            or groups % 4 or table % 16):
        raise ValueError("unsupported index layout")
    end = total = 0
    for lo, size, first in segs_of(source):
        if lo < end or not size or first != total:
            raise ValueError("invalid segment order")
        total += size
        end = lo + size
    if total != count or end != h[23]:
        raise ValueError("inconsistent segment bounds")
    codes = list(codes)
    if sparse:
        if (not codes or codes[0] < end or codes[-1] >= 0x40000
                or any(a >= b for a, b in zip(codes, codes[1:]))):
            raise ValueError("expected increasing IDs after last segment")
    elif not codes or end + len(codes) > 0x40000 or codes != list(range(end, end+len(codes))):
        raise ValueError("expected contiguous IDs after last segment")
    ranges = segs_of(source)
    slots = []
    for key in codes:
        # At most one lookup group's worth of holes between appended IDs.
        # Never bridge the distance from an existing pack to a new island.
        if key != end and (not slots or key - end >= 16):
            if len(ranges) == 96:
                raise ValueError("segment limit exceeded")
            ranges.append((key, 0, count + len(slots)))
            end = key
        slots.extend([None] * (key - end))
        slots.append(key)
        lo, _, first = ranges[-1]
        ranges[-1] = (lo, key + 1 - lo, first)
        end = key + 1
    total = count + len(slots)
    more_groups = (total + 15) // 16 - group_count
    new_lens = lens + 12 * (len(ranges) - nseg)
    shift = (new_lens - lens + len(slots) + 4*more_groups + 15) & ~15
    new_table = table + shift
    new_groups = groups + shift - 4*more_groups
    if new_table + table_size > bits or any(source[table+table_size:new_table+table_size]):
        raise ValueError("insufficient header padding")
    cursor = bits
    for i in range(group_count):
        start = bits + struct.unpack_from(">I", source, groups+4*i)[0]
        if start < cursor:
            raise ValueError("overlapping or reordered groups")
        cursor = start + sum(source[lens+16*i:lens+min(count, 16*i+16)])
    if cursor + 8 > used or any(source[cursor:used]):
        raise ValueError("invalid stream padding")

    out = bytearray(source)
    struct.pack_into(">II", out, 8, len(ranges), total)
    struct.pack_into(">III", out, 24, new_lens, new_groups, new_table)
    struct.pack_into(">I", out, 44, total)
    struct.pack_into(">I", out, 92, end)
    for j, span in enumerate(ranges):
        struct.pack_into(">III", out, seg+12*j, *span)
    out[new_lens:new_lens+count] = source[lens:lens+count]
    out[new_groups:new_table] = source[groups:table] + bytes(4*more_groups)
    out[new_table:new_table+table_size] = source[table:table+table_size]
    encode = _tile_encoder(source)
    for i, key in enumerate(slots, count):
        if key is None:
            payload = b"\0"  # Length 1 falls through. Length 0 would cache a blank.
        else:
            pixels = graphics[key].tobytes()
            if not any(pixels):
                raise ValueError("expected nonblank tile")
            payload = encode(pixels)
            if not 2 <= len(payload) <= 255:
                raise ValueError("invalid encoding")
        if cursor + len(payload) + 8 > used:
            raise ValueError("invalid encoding or insufficient stream padding")
        if i % 16 == 0:
            struct.pack_into(">I", out, new_groups+4*(i//16), cursor-bits)
        out[new_lens+i] = len(payload)
        out[cursor:cursor+len(payload)] = payload
        cursor += len(payload)
    result = bytes(out)
    verify_union(result, [source])
    decode = vlc.read1(result)
    if any(decode(k) != graphics[k].tobytes() for k in codes):
        raise ValueError("appended pixels differ")
    return result


def align_extension(source, extended):
    """Keep VLC2 fixed and preserve SH-2 cache indices on an extended pack.

    MVT6 reads each header section through its own file offset. Place the
    group index before lengths, then copy the dictionary after VLC2. Move
    only displaced stream groups, by whole pages into existing tail space.
    Pass the original twice for the matching control. Terminal layout only.
    """
    pages = loader_pages(source)
    for blob in (source, extended):
        check_saturn_widths(blob)
        if loader_pages(blob) != pages:
            raise ValueError("page split changed")
    old, h = (struct.unpack_from(">24I", blob) for blob in (source, extended))
    count, lens = h[3], h[6]
    if (h[:3] != old[:3] or h[4:7] != old[4:7] or h[9:11] != old[9:11]
            or h[12:23] != old[12:23] or not 0 < old[3] <= count <= 0x40000
            or not 1 <= h[2] <= 96 or not 0 < h[12] <= 256 or not h[15]
            or h[11] != count or old[11] != old[3] or h[23]-old[23] != count-old[3]):
        raise ValueError("incompatible extension")
    for header in (old, h):
        if (header[4] < 96 or header[4]+4*header[12] > header[5]
                or header[5]+12*header[2] > lens or lens+header[3] > header[7]
                or header[7]+4*((header[3]+15)//16) > header[8]
                or header[7] % 4 or header[8] % 16 or header[9] % 2):
            raise ValueError("invalid original layout")
    before, after = segs_of(source), segs_of(extended)
    if (before[:-1] != after[:-1] or before[-1][::2] != after[-1][::2]
            or after[-1][1]-before[-1][1] != count-old[3]):
        raise ValueError("changed segment map")
    cursor = last = 0
    for lo, size, index in after:
        if not size or lo < last or index != cursor:
            raise ValueError("invalid segment map")
        last, cursor = lo+size, cursor+size
    if last != h[23] or last > 0x40000 or cursor != count:
        raise ValueError("inconsistent segment map")

    def place(after, original):
        return after + (original-after) % 1024

    seg_bytes, dict_bytes = h[2]*12, h[12]*4
    indices = 4*((count+15)//16)
    seg = place(96, old[5])
    groups = place(seg+seg_bytes, old[7])
    lengths_at = place(groups+indices, lens)
    table = old[8]
    dictionary = place(table+h[15], old[4])
    bits = max(h[9], (dictionary+dict_bytes+15) & ~15)
    if lengths_at+count > table or bits > min(pages[0]*4096, 0x20000):
        raise ValueError("insufficient aligned header")
    tables = extended[h[8]:h[8]+h[15]]
    if (tables != source[table:table+old[15]]
            or source[lens:lens+old[3]] != extended[lens:lens+old[3]]
            or source[old[4]:old[5]] != extended[h[4]:h[5]]
            or any(extended[h[8]+h[15]:h[9]])):
        raise ValueError("changed tables, original lengths or padding")
    spans = []
    cursor = h[9]
    for i in range(0, count, 16):
        start = h[9] + struct.unpack_from(">I", extended, h[7]+i//4)[0]
        end = start + sum(extended[lens+i:lens+min(count, i+16)])
        if start < cursor or end+8 > h[10]:
            raise ValueError("invalid group extent")
        if i < old[3]:
            orig = old[9] + struct.unpack_from(">I", source, old[7]+i//4)[0]
            stop = start + sum(source[lens+i:lens+min(old[3], i+16)])
            if start != orig or source[start:stop] != extended[start:stop]:
                raise ValueError("changed original stream")
        spans.append((start, end))
        cursor = end
    prefix = max((end for start, end in spans if start < bits), default=h[9])
    delta = (len(source)-prefix-8) // 4096 * 4096
    used = h[10]
    if prefix > h[9]:
        dest = h[9]+delta
        if dest < max(cursor+8, bits) or any(extended[dest:prefix+delta+8]):
            raise ValueError("insufficient aligned tail")
        used = max(used, (prefix+delta+8+2047) & ~2047)
    out = bytearray(extended)
    out[96:bits] = bytes(bits-96)
    out[seg:seg+seg_bytes] = extended[h[5]:h[5]+seg_bytes]
    out[lengths_at:lengths_at+count] = extended[lens:lens+count]
    out[table:table+len(tables)] = tables
    out[dictionary:dictionary+dict_bytes] = extended[h[4]:h[4]+dict_bytes]
    struct.pack_into(">7I", out, 16, dictionary, seg, lengths_at, groups, table, bits, used)
    for j, (start, end) in enumerate(spans):
        new = start + delta if start < bits else start
        if new < bits:
            raise ValueError("invalid relocated start")
        struct.pack_into(">I", out, groups+4*j, new-bits)
        if new != start:
            out[new:new+end-start] = extended[start:end]
    result = bytes(out)
    if loader_pages(result) != pages:
        raise ValueError("page split changed")
    verify_union(result, [source, extended])
    return result


def _indexed_stream(blob):
    """Yield slot, byte position, encoded length and SH-2 copy-path flag."""
    check_saturn_widths(blob)
    head, _ = loader_pages(blob)
    count, = struct.unpack_from(">I", blob, 12)
    lens, groups, table, bits, used = struct.unpack_from(">5I", blob, 24)
    if not (count and 96 <= lens and lens + count <= groups
            and groups + 4 * ((count + 15) // 16) <= table <= bits):
        raise ValueError("invalid stream index")
    for i in range(0, count, 16):
        base, = struct.unpack_from(">I", blob, groups + 4 * (i // 16))
        pos = bits + base
        for slot, size in enumerate(blob[lens+i:lens+min(i+16, count)], i):
            if size > 1:
                if pos + size + 8 > used:
                    raise ValueError("payload exceeds guarded stream")
            cross = (size > 1 and pos % 4096 + size + 4 > 4096
                     and pos // 4096 + 1 >= head)
            yield slot, pos, size, cross
            pos += size


def crossing_count(blob):
    """Count payloads taking the copy path once per slot, independent of demand."""
    return sum(cross for _, _, _, cross in _indexed_stream(blob))


def demand_pages(blob, codes):
    """File-relative 4 KiB pages sufficient for a restricted key set.

    Keep the complete contiguous header. Include the full aligned scratch
    copy on crossings, and reserve decoder lookahead for direct reads.
    This is an offline estimate. The unmodified loader owns every page.
    """
    if len(blob) < 96:
        raise ValueError("truncated MVT6 header")
    codes = tuple(codes)
    if not codes or any(type(k) is not int or not 0 <= k < 0x40000 for k in codes):
        raise ValueError("invalid key set")
    wanted = set(codes)
    lower, upper = struct.unpack_from(">II", blob, 88)
    if not lower <= min(wanted) <= max(wanted) < upper <= 0x40000:
        raise ValueError("key outside decoder bounds")
    entries = list(_indexed_stream(blob))
    head, _ = loader_pages(blob)
    segments, = struct.unpack_from(">I", blob, 8)
    start, lens = struct.unpack_from(">II", blob, 20)
    if not 0 < segments <= 96 or not 96 <= start <= lens-12*segments:
        raise ValueError("invalid segment table")
    pages = set(range(head))
    previous = next_slot = 0
    for low, count, base in segs_of(blob):
        if (not count or low < previous or low+count > 0x40000
                or base != next_slot or base+count > len(entries)):
            raise ValueError("invalid segment ordering or span")
        previous, next_slot = low+count, base+count
        for slot in range(base, next_slot):
            key = low+slot-base
            if key not in wanted:
                continue
            _, pos, size, cross = entries[slot]
            if size == 1:
                raise ValueError("requested filler slot")
            wanted.remove(key)
            if size:
                end = (pos & ~1)+size+6 if cross else pos+size+4
                pages.update(range(pos//4096, (end-1)//4096+1))
    if next_slot != len(entries) or wanted:
        raise ValueError("incomplete segment or absent key")
    return frozenset(pages)


def page_local_trial(source):
    """Spend tail padding on reducing page copies, without route-specific data.

    Keep groups in physical order. Shift subsequent groups together so the
    decoder can read each tile plus lookahead without a scattered-page copy.
    """
    head, _ = loader_pages(source)
    groups, _, start = struct.unpack_from(">3I", source, 28)
    entries = list(_indexed_stream(source))
    physical = []
    for first in range(0, len(entries), 16):
        live = [(p, n) for _, p, n, _ in entries[first:first+16] if n > 1]
        if live:
            physical.append((live[0][0], sum(live[-1]), first, live))
    physical.sort()
    end = max((b for _, b, _, _ in physical), default=start)
    spare = len(source) - end - 8
    if spare <= 0 or not physical:
        return source
    out = bytearray(source)
    # For each number of avoided crossings keep the smallest cumulative
    # displacement. Any larger displacement can be added at the next group.
    # Score every group spanning a boundary at any feasible displacement.
    states = {0: (0, None)}
    for a, b, first, live in physical:
        if a//4096 == (b+spare+3)//4096:
            continue
        def crosses(offset):
            return sum((p+offset)%4096+n+4 > 4096 and
                       (p+offset)//4096+1 >= head for p, n in live)
        following = {}
        for cost, (shift, history) in states.items():
            penalty = crosses(shift)
            if cost+penalty not in following or shift < following[cost+penalty][0]:
                following[cost+penalty] = shift, history
            if penalty:
                for offset in range(shift+1, spare+1):
                    value = crosses(offset)
                    if value >= penalty:
                        continue
                    penalty = value
                    if cost+value not in following or offset < following[cost+value][0]:
                        following[cost+value] = offset, (first, offset, history)
                    if not value:
                        break
        states = {}
        limit = spare+1
        for cost in sorted(following):
            if following[cost][0] < limit:
                states[cost] = following[cost]
                limit = following[cost][0]
    changes = {}
    _, history = states[min(states)]
    while history:
        first, offset, history = history
        changes[first] = offset
    shift = 0
    for a, b, first, live in physical:
        shift = changes.get(first, shift)
        if shift:
            field = groups + (first//16)*4
            base, = struct.unpack_from(">I", source, field)
            struct.pack_into(">I", out, field, base+shift)
            out[a+shift:b+shift] = source[a:b]
    struct.pack_into(">I", out, 40, (end+shift+8+2047) & ~2047)
    result = bytes(out)
    if crossing_count(result) != min(states):
        raise ValueError("unexpected page crossing count")
    if crossing_count(result) >= crossing_count(source):
        return source
    if loader_pages(result) != loader_pages(source):
        raise ValueError("invalid page-local layout")
    verify_union(result, [source])
    return result


def align_compact_stream(source, *, demand=None):
    """Use tail padding to minimize crossing tiles at fixed file/header pages.

    Optional key counts prioritize sampled requests without increasing the
    static minimum. Only include requests served by this pack. No cache or
    execution time is modeled.
    """
    head, _ = loader_pages(source)
    start, = struct.unpack_from(">I", source, 36)
    stop = start
    ranges = [0] * (4096 + 1)
    weighted = [0] * len(ranges)
    weights = {}
    if demand is not None:
        slots = {lo+j: base+j for lo, n, base in segs_of(source) for j in range(n)}
        sizes = lengths(source)
        for key, count in demand.items():
            if sizes.get(key, 1) <= 1 or type(count) is not int or count <= 0:
                raise ValueError("expected positive demand for a payload")
            weights[slots[key]] = count
    for slot, pos, size, _ in _indexed_stream(source):
        weight = weights.get(slot, 0)
        if size <= 1:
            continue
        stop = max(stop, pos + size)
        # The last four bytes of lookahead must fit in the same page.
        # Earlier header pages are contiguous and can be read directly.
        boundary = max(head * 4096, (pos // 4096 + 1) * 4096)
        left = max(0, boundary - pos - size - 3)
        right = min(4096, boundary - pos)
        if left < right:
            ranges[left] += 1
            ranges[right] -= 1
            weighted[left] += weight
            weighted[right] -= weight
        # An initially crossing tile may approach a second boundary.
        if boundary - pos < size + 4:
            next_left = boundary + 4096 - pos - size - 3
            ranges[next_left] += 1
            weighted[next_left] += weight
    limit = min(head * 4096 - start, len(source) - stop - 8)
    if limit < 0:
        raise ValueError("missing stream guard")
    count = requests = 0
    best = None
    for shift in range(limit + 1):
        count += ranges[shift]
        requests += weighted[shift]
        candidate = count, requests, shift
        if shift % 4 == 0 and (best is None or candidate < best):
            best = candidate
    expected, sampled, shift = best
    result = compact_stream(source, min_start=start+shift)
    if loader_pages(result) != loader_pages(source) or crossing_count(result) != expected:
        raise ValueError("unexpected aligned stream layout")
    if sum(weights.get(i, 0) for i, _, _, cross in _indexed_stream(result) if cross) != sampled:
        raise ValueError("unexpected weighted crossing count")
    return result


def recode_payload_trial(source):
    """Lossless standalone host trial using the pack's original VLC2 tables.

    Keep the original payload on ties. Do not depend on a second pack being
    resident. Rebuild group starts and byte lengths, then check every tile.
    """
    check_saturn_widths(source)
    loader_pages(source)
    encode = _tile_encoder(source)
    read = vlc.read1(source)
    lens, groups, _, start = struct.unpack_from(">4I", source, 24)
    codes = {base+j: lo+j for lo, count, base in segs_of(source)
             for j in range(count)}
    trial = bytearray(source[:start])
    for slot, pos, length, _ in _indexed_stream(source):
        if slot % 16 == 0:
            struct.pack_into(">I", trial, groups + 4*(slot//16), len(trial)-start)
        if length <= 1:
            trial.extend(bytes(length))
            continue
        candidate = encode(read(codes[slot]))
        if 1 < len(candidate) < length:
            trial[lens+slot] = len(candidate)
            trial.extend(candidate)
        else:
            trial.extend(source[pos:pos+length])
    result = align_compact_stream(compact_stream(trial))
    have = lengths(result)
    for code, size in lengths(source).items():
        if size <= 1 and have.get(code) != size:
            raise ValueError("changed gap or blank")
    verify_union(result, [source])
    return result


def shared_payload_trial(source, providers):
    """In-memory host trial only. Assume every provider is ready throughout use.

    Model one-byte gaps for identical keys and pixels, retaining the original
    index and tables. A provider blank vetoes removal regardless of priority.
    Does not establish loader order, presence in other teams or live coverage.
    """
    check_saturn_widths(source)
    loader_pages(source)
    own = lengths(source)
    eligible = {k for k, v in own.items() if v > 1}
    read = vlc.read1(source)
    shared, conflicts = set(), set()
    for other in providers:
        check_saturn_widths(other)
        loader_pages(other)
        if other[:8] == source[:8]:
            raise ValueError("same pack cannot supply itself")
        sizes = lengths(other)
        decode = vlc.read1(other)
        for key in eligible.intersection(sizes):
            if sizes[key] == 1:
                continue
            if not sizes[key] or read(key) != decode(key):
                conflicts.add(key)
            else:
                shared.add(key)
    shared -= conflicts
    slots = {base + j for lo, count, base in segs_of(source)
             for j in range(count) if lo + j in shared}
    # Rebuild groups before trimming. Changing a length in place would
    # shift the decoder's prefix sum for every later key in that group.
    lens, groups, _, start = struct.unpack_from(">4I", source, 24)
    trial = bytearray(source[:start])
    for slot, pos, length, _ in _indexed_stream(source):
        if slot % 16 == 0:
            struct.pack_into(">I", trial, groups + 4*(slot//16), len(trial)-start)
        if slot in slots:
            trial[lens+slot] = 1
            trial.append(0)
        elif length > 1:
            trial.extend(source[pos:pos+length])
        elif length == 1:
            trial.append(0)
    result = compact_stream(trial)
    loader_pages(result)
    expected = {k: 1 if k in shared else v for k, v in own.items()}
    if lengths(result) != expected:
        raise ValueError("unexpected coverage change")
    decode = vlc.read1(result)
    for key in eligible - shared:
        if read(key) != decode(key):
            raise ValueError(f"changed retained tile at {key:#x}")
    return shared, result


def compact_stream(blob, *, min_start=0):
    """Keep each 16-entry group's internal offsets, omitting unused edges."""
    count, = struct.unpack_from(">I", blob, 12)
    lengths_at, groups_at, table, bits = struct.unpack_from(">4I", blob, 24)
    table_size, = struct.unpack_from(">I", blob, 60)
    start = max((table + table_size + 3) & ~3, min_start)
    out = bytearray(blob[:start])
    for i in range(0, count, 16):
        sizes = blob[lengths_at+i:lengths_at+min(i+16, count)]
        live = [j for j, size in enumerate(sizes) if size > 1]
        slot = groups_at + 4 * (i // 16)
        base, = struct.unpack_from(">I", blob, slot)
        if not live:
            struct.pack_into(">I", out, slot, 0)
            continue
        # A gap still contributes one byte to the decoder's prefix sum.
        left = sum(sizes[:live[0]])
        right = sum(sizes[:live[-1]+1])
        if len(out) - start < left:
            out.extend(bytes(left - (len(out) - start)))
        struct.pack_into(">I", out, slot, len(out) - start - left)
        out.extend(blob[bits+base+left:bits+base+right])
    out.extend(bytes(8))  # decoder lookahead
    struct.pack_into(">II", out, 36, start, (len(out)+2047) & ~2047)
    out.extend(bytes(-len(out) % 4096))
    return bytes(out)


def _fit_stream(blob, payload, gaps, pages, *, trim_edges=False):
    """Rewrite group offsets and sizes while keeping the source page split.

    The loader reserves contiguous pages through bits_off, then scatter
    pages. A filler consumes one byte in prefix sums even though the
    decoder skips it. Explicit blanks consume none. Keep eight guard bytes.
    """
    head, scatter = pages
    count, = struct.unpack_from(">I", blob, 12)
    lens, groups, table = struct.unpack_from(">III", blob, 24)
    table_size, = struct.unpack_from(">I", blob, 60)
    if count != len(payload) or not 1 <= head <= 32 or not 0 <= scatter <= 256:
        raise ValueError("invalid stream geometry")
    start = max((table + table_size + 3) & ~3, (head - 1) * 4096 + 4)
    if start > head * 4096:
        raise ValueError("tables exceed original header pages")
    limit = (head + scatter) * 4096
    out = bytearray(blob[:table + table_size])
    out.extend(bytes(start - len(out)))
    encode = _tile_encoder(blob)
    for i, pixels in enumerate(payload):
        if i % 16 == 0:
            struct.pack_into(">I", out, groups + (i // 16) * 4, len(out) - start)
        if pixels is None:
            data = bytes(1 if i in gaps else 0)
        else:
            data = encode(pixels)
            if not 2 <= len(data) <= 255:
                raise ValueError("invalid VLC2 tile size")
        out[lens + i] = len(data)
        out.extend(data)
    if trim_edges:
        # Re-encoding may exceed the budget before group edges are removed.
        # Preserve bits_off even when the table would fit one fewer page.
        struct.pack_into(">I", out, 36, start)
        out = bytearray(compact_stream(out, min_start=start))
        if len(out) > limit:
            raise ValueError("trimmed stream exceeds original pages")
        out.extend(bytes(limit - len(out)))
        return bytes(out)
    if len(out) + 8 > limit:
        raise ValueError(f"stream exceeds original pages by {len(out) + 8 - limit} bytes")
    used = (len(out) + 8 + 2047) & ~2047
    struct.pack_into(">II", out, 36, start, used)
    out.extend(bytes(limit - len(out)))
    return bytes(out)


def encode_checked(tiles, fid, clusters, max_pages, *, compact=False, compact_tables=None,
                   fit=None, trim_edges=False):
    if trim_edges and fit is None:
        raise ValueError("edge trimming requires a page split")
    # A blank claims its tile. A gap must let the loader try the next pack.
    spans, _ = bridge([(lo, n, 0) for lo, n in codec.M.segments(sorted(tiles))])
    codes = [c for lo, n in spans for c in range(lo, lo + n)]
    payload = [tiles.get(c) for c in codes]
    gaps = {i for i, c in enumerate(codes) if c not in tiles}
    options = dict(K=clusters, W1=6, WR=5, WD=6, lmax=12)
    if compact:
        options.update(lmax=11, dictN=112)
    if compact_tables is not None:
        k, entries = compact_tables
        if not compact or not 1 <= k <= 64 or not 1 <= entries <= 256:
            raise ValueError("invalid compact tables")
        options.update(K=k, dictN=entries)
    enc = codec.encode_file(payload, options)
    blob, _ = codec.serialize(fid, codes, payload, with_fill(enc, codes, payload, gaps))
    result = vlc.convert(blob)
    if trim_edges:
        result = _fit_stream(result, payload, gaps, fit, trim_edges=True)
    elif fit is not None:
        result = _fit_stream(result, payload, gaps, fit)
    elif compact:
        result = compact_stream(result)
    check_saturn_widths(result)
    loader_pages(result)
    if len(result) > max_pages * 4096:
        raise ValueError(f"needs {len(result) // 4096} pages, budget {max_pages}")
    if len(segs_of(result)) > 96 or {c for c, n in lengths(result).items() if n != 1} != set(tiles):
        raise ValueError("invalid segment count or coverage")
    check = vlc.read1(result)
    for c, tile in tiles.items():
        if check(c) != tile:
            raise ValueError(f"pixel mismatch at {c:#x}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "graphics", "codes", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--max-pages", type=int, required=True)
    parser.add_argument("--relocate", type=int, nargs=3, action="append",
                        metavar=("INDEX", "OLD", "NEW"),
                        help="move a group before --group-hole, using original byte addresses")
    parser.add_argument("--use-tail", action="store_true",
                        help="include trailing free space except the decoder lookahead")
    parser.add_argument("--same-pages", action="store_true",
                        help="require unchanged contiguous header and data page counts")
    parser.add_argument("--compact", action="store_true", help="try smaller tables and omit unused group edges")
    parser.add_argument("--trim-edges", action="store_true",
                        help="omit unused group edges after --fit-stream, retaining the page split")
    parser.add_argument("--max-crossings", type=int,
                        help="limit static page-crossing payloads before writing the pack")
    parser.add_argument("--fit-stream", action="store_true",
                        help="minimize tile streams within the original page split (requires --compact --same-pages)")
    parser.add_argument("--compact-tables", type=int, nargs=2, metavar=("CLUSTERS", "DICTIONARY"),
                        help="override compact cluster count and dictionary limit (requires --compact)")
    parser.add_argument("--align-extension", action="store_true",
                        help="preserve original cache indices for an appended segment")
    parser.add_argument("--append-segment", action="store_true",
                        help="extend the final contiguous range using the existing tables")
    parser.add_argument("--append-sparse", action="store_true",
                        help="append increasing IDs beyond the final range using spare padding")
    parser.add_argument("--fill-gap", action="store_true",
                        help="fill one indexed gap using existing tables and unused padding")
    parser.add_argument("--ordered-gaps", action="store_true",
                        help="fill gaps in file order and reuse vacated stream space")
    parser.add_argument("--group-hole", action="store_true",
                        help="move one group with multiple gaps into unused stream space")
    parser.add_argument("--preserve", action="append", type=Path, default=[],
                        help="require all tiles and blanks from a prior same-ID trial (repeatable)")
    args = parser.parse_args()
    if args.trim_edges and not args.fit_stream:
        parser.error("--trim-edges requires --fit-stream")
    if args.fit_stream and not (args.same_pages and args.compact):
        parser.error("--fit-stream requires --same-pages and --compact")
    if args.compact_tables and not args.compact:
        parser.error("--compact-tables requires --compact")
    ids = [int(s, 16) for s in args.codes.read_text().split()]
    source = args.source.read_bytes()
    graphics = np.load(args.graphics, mmap_mode="r")
    if (args.relocate or args.use_tail) and not args.group_hole:
        parser.error("--relocate and --use-tail require --group-hole")
    if args.align_extension and not args.append_segment:
        parser.error("--align-extension requires --append-segment")
    if args.append_segment and args.append_sparse:
        parser.error("choose one append mode")
    if args.append_segment or args.append_sparse:
        if args.compact or args.fill_gap or args.ordered_gaps or args.group_hole:
            parser.error("append modes require the original stream and tables")
        result = append_segment(source, graphics, ids, args.max_pages, sparse=args.append_sparse)
        if args.align_extension:
            result = align_extension(source, result)
    elif args.group_hole:
        if args.compact or args.fill_gap or args.ordered_gaps:
            parser.error("--group-hole requires the original tables and a single group")
        prepared = relocate_groups(source, args.relocate) if args.relocate else source
        result = fill_group_hole(prepared, graphics, ids, args.max_pages,
                                 use_tail=args.use_tail)
    elif args.ordered_gaps:
        if args.compact or args.fill_gap:
            parser.error("--ordered-gaps cannot be combined with --compact or --fill-gap")
        result = fill_ordered_gaps(source, graphics, ids, args.max_pages)
    else:
        ids = set(ids)
        result = extend(source, graphics, ids, args.max_pages, same_pages=args.same_pages,
                        compact=args.compact, single_gap=args.fill_gap, compact_tables=args.compact_tables,
                        fit_stream=args.fit_stream, trim_edges=args.trim_edges)
    if args.max_crossings is not None:
        crossings = crossing_count(result)
        if crossings > args.max_crossings:
            parser.error(f"{crossings} crossing payloads exceed limit {args.max_crossings}")
        print(crossings, "crossing payloads")
    if args.preserve:
        verify_union(result, (path.read_bytes() for path in args.preserve))
    with args.output.open("xb") as out:
        out.write(result)
    print(len(ids), "requested IDs,", len(result) // 4096, "pages")
