"""Host-only placement of program 58 in a private copy of the block at ROMD sector 5412.

No image output. The timings refer to the unchanged carrier and original disc
request, not a guest copy, decode, or speedup. All packet words are big endian.
"""
from hashlib import sha256
from pathlib import Path
import struct
import sys

from action_preload import block_sum
from compare import require, step_records
from fight_budget import decode
from program_residency import HEADER, ENTRY, size_of, report as residency
from retain_padding import SOURCE, TAIL, LIMIT, carrier
from slot_pressure import BASES, directory

MAKER = Path(__file__).resolve().parents[3]/"maker"
sys.path[:0] = [str(MAKER/"disc"), str(MAKER/"data")]
try:
    from ovl_sums import total
    from romd_blk import pack
finally:
    del sys.path[:2]

GROUP, SECTOR, LENGTH = 58, 499, 7552
AT, PAGE, COUNT = SOURCE*2048, 2048, 4
DEST = 0x02797000
PACKET_BYTES = 6136
BLOCK_TARGET = 0x202369e0
PACKET_TARGET = BLOCK_TARGET + TAIL


def source(ovl):
    require(len(ovl) >= 4096 and total(ovl[:4096]) == 0x4f564c45, "Bad OVLE seal")
    table = directory(ovl)
    require(table.get(SECTOR) == (GROUP, COUNT) and
            all(start == SECTOR or start+n <= SECTOR or start >= SECTOR+COUNT
                for start, (_, n) in table.items()), "Wrong or aliased program extent")
    high, _, low, n = struct.unpack_from(">4H", ovl, 8+8*GROUP)
    raw = bytes(ovl[SECTOR*PAGE:(SECTOR+COUNT)*PAGE])
    checksum = high << 16 | low
    require(n == LENGTH and not any(raw[n:]) and checksum and total(raw[:n]) == checksum,
            "Wrong program size, padding or checksum")
    return raw, checksum


def opening(romd):
    block = romd[AT:AT+8192]
    carrier(block)
    require(not any(block[TAIL:]), "Occupied carrier")
    return block


def build(ovl, romd):
    """Return one sealed 8192-byte block. Never modify either input."""
    block = bytearray(opening(romd))
    raw, checksum = source(ovl)
    estimate = size_of(raw[:LENGTH], pack)
    require(estimate["storage"] == "packed" and estimate["bytes"]+HEADER <= LIMIT,
            "Program exceeds carrier")
    payload = bytearray(struct.pack(">HHI", GROUP, LENGTH, checksum))
    for i, size in enumerate(estimate["chunks"]):
        page = raw[i*PAGE:(i+1)*PAGE]
        data = pack(page) if size < PAGE else page
        require(len(data) == size, "Encoder changed")
        payload += struct.pack(">HH", SECTOR+i, size) + data + bytes(-size % 4)
    require(len(payload) == estimate["bytes"], "Packet size disagrees with planner")
    struct.pack_into(">4sHH", block, TAIL, b"PG01", 1, len(payload))
    block[TAIL+HEADER:TAIL+HEADER+len(payload)] = payload
    struct.pack_into(">I", block, 0, block_sum(block[4:]))
    restore(ovl, romd, block)
    return bytes(block)


def restore(ovl, romd, block):
    """Check metadata, stream boundaries, padding and exact unrelocated bytes."""
    original = opening(romd)
    carrier(block)
    require(block[4:TAIL] == original[4:TAIL], "Changed original entry")
    raw, checksum = source(ovl)
    magic, count, n = struct.unpack_from(">4sHH", block, TAIL)
    require((magic, count) == (b"PG01", 1) and ENTRY <= n <= LIMIT-HEADER, "Bad packet")
    pos = TAIL+HEADER
    end = pos+n
    require(struct.unpack_from(">HHI", block, pos) == (GROUP, LENGTH, checksum),
            "Wrong program descriptor")
    pos += ENTRY
    out = bytearray()
    for i in range(COUNT):
        require(pos+4 <= end, "Missing chunk")
        sector, length = struct.unpack_from(">HH", block, pos)
        pos += 4
        after = pos+length+(-length % 4)
        require(sector == SECTOR+i and 0 < length <= PAGE and after <= end and
                not any(block[pos+length:after]), "Invalid sector mapping, size or alignment")
        out += decode(block[pos:pos+length], PAGE)
        pos = after
    require(pos == end and not any(block[end:]), "Unexpected trailing data")
    require(total(out[:LENGTH]) == checksum and out == raw, "Restored program differs")
    return bytes(out[:LENGTH])


def attach(ovl, romd):
    """Opt-in substitution in memory only. Original ROMD is never mutated."""
    return bytes(romd[:AT]) + build(ovl, romd) + bytes(romd[AT+8192:])


def with_adapter(block, code):
    """Append the private SH-2 routine only after build verified this exact packet."""
    carrier(block)
    pos = TAIL+PACKET_BYTES
    require(block[TAIL:TAIL+8] == struct.pack(">4sHH", b"PG01", 1, PACKET_BYTES-HEADER)
            and not any(block[pos:]) and 0 < len(code) <= LIMIT-PACKET_BYTES
            and len(code) % 2 == 0, "Bad program adapter extent")
    out = bytearray(block)
    out[pos:pos+len(code)] = code
    struct.pack_into(">I", out, 0, block_sum(out[4:]))
    carrier(out)
    return bytes(out)


def native(ovl, romd, library, *, mutate=False):
    """Exercise the same C decoder with private data and guard both ends of its output."""
    import ctypes as ct
    fn = ct.CDLL(str(library.resolve())).m17_restore
    fn.argtypes = [ct.c_char_p, ct.c_uint, ct.c_uint, ct.c_void_p, ct.c_uint]
    fn.restype = ct.c_int
    block = build(ovl, romd)
    packet = block[TAIL:TAIL+PACKET_BYTES]
    raw, _ = source(ovl)
    guard = b"\xad"*16
    scratch = ct.create_string_buffer(len(raw)+32)

    def attempt(data, group=GROUP, cap=len(raw)):
        ct.memset(scratch, 173, len(scratch))
        ok = fn(data, len(data), group, ct.byref(scratch, 16), cap)
        require(scratch.raw[:16] == scratch.raw[-16:] == guard, "Guard overwritten")
        require(ok in (0, 1) and (not ok or scratch.raw[16:-16] == raw), "Invalid restore")
        return ok

    require(attempt(packet) and not attempt(packet[:-1]) and not attempt(packet, group=57)
            and not attempt(packet, cap=len(raw)-1), "Decoder gate failed")
    cases = 0
    if mutate:
        for i in range(len(packet)):
            changed = bytearray(packet)
            changed[i] ^= 1
            attempt(bytes(changed))
            cases += 1
    return dict(bytes=len(raw), mutations=cases)


def relocate(raw, dst=DEST):
    """Mirror keep9.h ovl_fix for the observed slot, with bounds checks."""
    require(len(raw) == LENGTH and dst == DEST, "Unexpected program or slot")
    code, count, offset = struct.unpack_from(">HHI", raw, LENGTH-8)
    require(code % 2 == 0 and code+count*2 <= LENGTH-8 and offset <= LENGTH, "Bad footer")
    fixed = bytearray(raw)
    for pos, in struct.iter_unpack(">H", raw[code:code+count*2]):
        require(pos % 2 == 0 and pos+4 <= code, "Bad relocation position")
        word, = struct.unpack_from(">I", fixed, pos)
        struct.pack_into(">I", fixed, pos, (word+dst-BASES[0]) & 0xffffffff)
    return bytes(fixed), dst+offset if offset else 0


def timing(read):
    fields, _ = step_records(read("step.tsv"), 4000)
    rows = [line.split() for line in read("ldchk.tsv").splitlines()
            if fields[0] <= int(line.split()[0]) < fields[-1]]
    arrivals = [int(r[0]) for r in rows if r[2:6] == [b"read", b"ROMD.BIN", b"5412", b"4"]]
    served = [int(r[0]) for r in rows if r[2:6] == [b"read", b"OVL.BIN", b"499", b"4"]]
    requests = [r for line in read("keep.tsv").splitlines()
                if (r := line.split())[2:5] == [b"load", b"0", b"58"]
                and fields[0] <= int(r[0]) < fields[-1]]
    require(len(arrivals) == len(served) == len(requests) == 1, "Ambiguous timing")
    request = requests[0]
    start = int(request[0])
    require(arrivals[0] < fields[1] and fields[15] <= start <= served[0] <= fields[16]
            and int(request[1]) == 16 and tuple(map(int, request[5:7])) == (DEST, 16384),
            "Unexpected demand timing or slot")
    return dict(opening=arrivals[0], request=start, delivered=served[0], update=15,
                lead=start-arrivals[0])


def report(ovl, cart, romd, files, recordings):
    """Check the unchanged recordings, then substitute only in a local ROMD copy."""
    plan = residency(ovl, cart, romd, files, recordings)
    candidate, = [r for r in plan["ranked"] if r["group"] == GROUP]
    modified = attach(ovl, romd)
    block = modified[AT:AT+8192]
    raw = restore(ovl, romd, block)
    fixed, opxa = relocate(raw)
    size = HEADER+struct.unpack_from(">H", block, TAIL+6)[0]
    packet = block[TAIL:TAIL+size]
    images = dict(original=opening(romd), block=block, packet=packet, raw=raw,
                  fixed=fixed, romd=modified)
    return dict(group=GROUP, used=size, free=LIMIT-size, opxa=opxa,
                sha256={key: sha256(data).hexdigest() for key, data in images.items()},
                timings={label: timing(read) for label, (read, _) in recordings.items()},
                overlap=candidate["by_input"])
