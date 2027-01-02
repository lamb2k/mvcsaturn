"""Host check for carrying first-use windows in the padding of a normal read."""
from collections import Counter
from pathlib import Path
import struct
import sys

from action_preload import block_sum
from compare import require, step_records
from fight_budget import decode
from park_check import music
from retain_pairs import history
from retain_sector import ORIGINS, observe

SOURCE = 5412
TAIL = 780
HEADER = 8
LIMIT = 8192 - TAIL


def carrier(block):
    require(len(block) == 8192 and block_sum(block[4:]) == struct.unpack_from(">I", block)[0],
            "Bad carrier checksum")
    # One sector at offset 12, three 256-byte units copied by rk_put.
    require(struct.unpack_from(">4H", block, 4) == (1, 0, 0x2442, 3), "Different carrier")


def sample(read, sizes, origin):
    observe(read, sizes, origin)
    data = read("step.tsv")
    f, _ = step_records(data, len(data.splitlines())-2)
    start = music(read, f[0])
    offered = [row.split() for row in read("ldchk.tsv").splitlines()
               if f[0] <= int(row.split()[0]) < start and row.split()[3] == b"ROMD.BIN"]
    require(any(row[4:8] == [b"5412", b"4", b"8192", b"same"] and int(row[0]) < f[1]
                for row in offered), "Carrier absent at update zero")
    return history(read, True)


def encode(data):
    # Use the same packer as the disc builder. No data leaves memory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"maker/data"))
    try:
        from romd_blk import pack
    finally:
        sys.path.pop(0)
    blob = pack(data)
    return blob if len(blob) < len(data) else data


def windows(route):
    for fill in route:
        k, x, n = fill.window
        if n == 1024 and x in (0, 1024):
            yield 2*k + x//1024, fill.other_window


def entry_size(romd, k):
    data = romd[k*1024:k*1024+1024]
    require(len(data) == 1024, "Short source")
    return 4 + ((len(encode(data))+3) & ~3)


def select(romd, routes):
    require(len(routes) == len(ORIGINS), "Expected three training routes")
    votes, risk, uses = Counter(), set(), Counter()
    for route in routes:
        hits = Counter(k for k, _ in windows(route))
        votes.update(hits.keys())
        uses.update(hits)
        risk.update(k for k, exposed in windows(route) if exposed)
    # Maximize route coverage first, then original misses, then spare bytes.
    best = {0: (0, 0, ())}
    for k in sorted(votes):
        if k in risk or votes[k] < 2:
            continue
        size = entry_size(romd, k)
        for total, (count, reads, old) in list(best.items()):
            if total+size <= LIMIT-HEADER:
                choice = (count+votes[k], reads+uses[k], old+(k,))
                best[total+size] = max(best.get(total+size, ()), choice)
    keys = max((count, reads, -total, keys) for total, (count, reads, keys) in best.items())[3]
    require(keys, "No safe windows")
    return keys


def build(romd, keys):
    block = bytearray(romd[2048*SOURCE:2048*SOURCE+8192])
    carrier(block)
    require(not any(block[TAIL:]) and keys and len(set(keys)) == len(keys), "Occupied or duplicate")
    payload = bytearray()
    for k in keys:
        plain = romd[k*1024:k*1024+1024]
        require(0 <= k < 7680 and len(plain) == 1024, "Invalid half sector")
        chunk = encode(plain)
        payload.extend(struct.pack(">HH", k, len(chunk)))
        payload.extend(chunk)
        payload.extend(bytes(-len(chunk) % 4))
    require(len(payload)+HEADER <= LIMIT, "Payload exceeds carrier")
    struct.pack_into(">4sHH", block, TAIL, b"RKH1", len(keys), len(payload))
    block[TAIL+HEADER:TAIL+HEADER+len(payload)] = payload
    struct.pack_into(">I", block, 0, block_sum(block[4:]))
    return bytes(block)


def verify(romd, block, keys):
    carrier(block)
    require(block[4:TAIL] == romd[SOURCE*2048+4:SOURCE*2048+TAIL], "Changed original copy")
    mark, count, length = struct.unpack_from(">4sHH", block, TAIL)
    require(mark == b"RKH1" and count == len(keys) and length <= LIMIT-HEADER, "Bad header")
    p, end = TAIL+HEADER, TAIL+HEADER+length
    for k in keys:
        require(p+4 <= end, "Missing entry")
        index, n = struct.unpack_from(">HH", block, p)
        p += 4
        require(index == k and 0 <= k < 7680 and 0 < n <= 1024 and p+n <= end, "Bad entry")
        require(decode(block[p:p+n], 1024) == romd[k*1024:k*1024+1024], "Changed window")
        require(not any(block[p+n:p+n+(-n % 4)]), "Changed padding")
        p += n+(-n % 4)
    require(p == end and not any(block[p:]), "Incorrect end")
    return p-TAIL


def verify_host(lib, romd, block, keys):
    import ctypes
    entry = ctypes.CDLL(str(lib.resolve())).entry
    entry.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
    entry.restype = ctypes.c_int
    packet = block[TAIL:TAIL+verify(romd, block, keys)]
    buf = ctypes.create_string_buffer(b"!"*1026, 1026)
    def read(k, data):
        ctypes.memset(buf, 33, len(buf))
        rc = entry(data, len(data), k, ctypes.byref(buf, 1))
        require(buf.raw[0] == buf.raw[-1] == 33, "Host overrun")
        return rc
    for k in keys:
        require(read(k, packet) == 1 and buf.raw[1:-1] == romd[k*1024:k*1024+1024],
                "Host byte mismatch")
    absent = next(k for k in range(7680) if k not in keys)
    require(not read(absent, packet), "False hit")
    for n in range(len(packet)):
        require(not read(keys[0], packet[:n]), "Accepted truncated packet")
    for invalid in (b"\x80\0", b"\x7f", b"\xf8\0", b"\0A"):
        data = struct.pack(">4s4H", b"RKH1", 1, 8, 1, len(invalid))
        require(not read(1, data+invalid.ljust(4, b"\0")), "Invalid stream accepted")
    return dict(checked=len(keys), truncations=len(packet))


def coverage(romd, keys, route):
    """Score a fixed packet on original misses, counting each stored entry once."""
    eligible = list(windows(route))
    matches = [(k, risk) for k, risk in eligible if k in keys]
    needed = sorted({k for k, _ in matches})
    size = sum(entry_size(romd, k) for k in needed)
    return dict(eligible=len(eligible), matched=len(matches), distinct=len(needed),
                exposed=sum(risk for _, risk in matches), keys=needed, entry_bytes=size)


def transfer(read, sizes, partner, stage):
    """Score the four match_transfer lineups on one input without changing the plan."""
    from action_preload import screen
    from compare import RECORD
    from match_transfer import collect, stage_prefix
    from retain_pairs import trace
    if stage == 0 and partner == 40 and len(read("step.tsv").splitlines()) == 4003:
        read = stage_prefix(read)
    collect(read, partner, stage)
    fields, _ = step_records(read("step.tsv"), 4000)
    require(0 not in screen(read("keep.tsv"), sizes, stage, blocks=True)["first_conflict"],
            "Slot zero reclaimed")
    rows = (r.split() for r in read("ldchk.tsv").splitlines())
    loads = [r for r in rows if fields[0] <= int(r[0]) < fields[4000]
             and r[3:5] == [b"ROMD.BIN", b"5412"]]
    require(len(loads) == 1 and int(loads[0][0]) < fields[1] and
            loads[0][5:8] == [b"4", b"8192", b"same"], "Unexpected carrier delivery")
    data = read("ranks.bin")
    if len(data) % (2*RECORD) == RECORD:
        # fill_ranks validates the terminal store at the excluded field.
        from granule_profile import fill_ranks
        fill_ranks(data, fields[0], fields[4000])
        data = data[:-RECORD]
    return trace(data, fields[4000], start=music(read, fields[0]))


def report(romd, routes, tests, library=None):
    keys = select(romd, routes)
    block = build(romd, keys)
    used = verify(romd, block, keys)
    rows = [coverage(romd, keys, route) for route in routes + tests]
    return dict(half_sectors=keys, used=used, free=LIMIT-used, routes=rows,
                host=verify_host(library, romd, block, keys) if library else None)


def main():
    import argparse
    import json
    from action_preload import requirements
    from drive_overlap import directory
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--library", type=Path, help="Host build of retain_copy.c")
    parser.add_argument("--transfer", type=Path, nargs=3, metavar=("PARTNER", "STAGE", "BOTH"),
                        help="Also score the other three passive 3948 matchups")
    parser.add_argument("--train", type=Path, nargs=3, required=True,
                        metavar=("DIR35000", "DIR8240", "DIR17100"))
    parser.add_argument("--test", type=Path, nargs=3, required=True,
                        metavar=("DIR3948", "DIR23000", "DIR30200"))
    args = parser.parse_args()
    with args.image.open("rb") as image:
        files = directory(image)
        def get(name):
            (a, b), = [(a, b) for a, b, n in files if n == name]
            image.seek((a-150)*2048)
            return image.read((b-a)*2048)
        romd = get("ROMD.BIN")
        sizes = requirements(get("OVL.BIN"), get("CART.BIN"))
    routes = [sample(lambda name: (path/name).read_bytes(), sizes, origin)
              for path, origin in zip(args.train+args.test, ORIGINS+(3948, 23000, 30200), strict=True)]
    result = report(romd, routes[:3], routes[3:], args.library)
    if args.transfer:
        result["transfer"] = []
        for path, (partner, stage) in zip([args.test[0], *args.transfer],
                                          [(40, 3), (2, 3), (40, 0), (2, 0)], strict=True):
            route = transfer(lambda name: (path/name).read_bytes(), sizes, partner, stage)
            result["transfer"].append(dict(partner=partner, stage=stage,
                                           **coverage(romd, result["half_sectors"], route)))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
