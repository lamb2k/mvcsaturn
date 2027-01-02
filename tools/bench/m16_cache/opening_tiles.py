"""Plan a temporary raw tile fallback for a verified match opening."""
import struct

from compare import require

START = 16 * 4096 + 2252
END = 17 * 4096
COUNT = 13
# Retrospective union of additional misses on the two pinned runs.
KEYS = (92517, 92524, 92525, 131156, 131160, 211571, 211583, 211750,
        211751, 211759, 211800, 211801, 211802)
RECORD = struct.Struct(">I128s")
CODE = 18 * 4096 + 512


def inputs(get, stub):
    import importlib.util
    from pathlib import Path
    # A separate build tree can already have its layout-1 codec loaded.
    path = Path(__file__).resolve().parents[3]/"maker/tools/gfx/mvt6_vlc2.py"
    spec = importlib.util.spec_from_file_location("opening_vlc", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    readers = [module.read2(get("MX%s.BIN" % n)) for n in ("09", "17", "32", "33")]
    return bundle(KEYS, readers), stub


def bundle(keys, readers):
    keys = sorted(keys)
    require(len(keys) == len(set(keys)) == COUNT, "Wrong tile count")
    out = bytearray()
    for key in keys:
        require(0 <= key < 262144, "Invalid tile key")
        values = {read(key) for read in readers}
        values.discard(None)
        require(len(values) == 1, "Missing or conflicting tile sources")
        value, = values
        require(isinstance(value, bytes) and len(value) == 128 and any(value), "Invalid tile")
        out.extend(RECORD.pack(key, value))
    return bytes(out)


def install(cold, records, code):
    """Only extend the final data page and the reserved stage code padding."""
    from sparse_replay import PREFIX, ENTRY
    require(len(cold) == 23*4096 and struct.unpack_from(">4H", cold) == (0x5347, 5, 223, 21) and
            len(records) == COUNT*RECORD.size and START+len(records) <= END and
            0 < len(code) <= 512 and len(code) % 4 == 0 and
            not any(cold[START:END]) and not any(cold[CODE:CODE+512]),
            "Unexpected opening layout")
    ends = [4*offset+length for _, _, offset, length in
            ENTRY.iter_unpack(cold[PREFIX:PREFIX+223*ENTRY.size])]
    require((max(ends)+3) & ~3 == START, "Changed end of packed data")
    rows = list(RECORD.iter_unpack(records))
    require(all(0 <= k < 262144 and any(v) for k, v in rows) and
            [k for k, _ in rows] == sorted({k for k, _ in rows}), "Invalid opening records")
    out = bytearray(cold)
    out[START:START+len(records)] = records
    out[CODE:CODE+len(code)] = code
    return out


def verify_calls(read):
    """Join completed guest calls to the independent per-field tile recorder."""
    from tile_index import events
    rows = [tuple(map(int, row.split())) for row in read("tile233.tsv").splitlines()]
    require(rows and all(len(r) == 6 for r in rows), "Incomplete tile calls")
    calls = [(f, key) for f, op, key, _ in events(read("slots.bin"))
             if op == "fetch" and rows[0][0] < f <= rows[-1][1]+1]
    require(len(calls) == len(rows), "Tile count mismatch")
    served = []
    for (field, key), (start, stop, step, requested, rc, ptr) in zip(calls, rows):
        # The call records completed fields. The slot recorder counts from one.
        require(start <= field-1 <= stop and 1 <= step <= 160 and key == requested,
                "Different opening tile fetch")
        if (rc, ptr) in ((-1, 0), (0, 0), (1, 0x060cf180)):
            continue
        require(rc == 1 and key in KEYS and ptr == 0x2274f8d0+RECORD.size*KEYS.index(key),
                "Incorrect tile source")
        served.append(key)
    require(sorted(served) == list(KEYS), "Incomplete tile coverage")
    return dict(calls=len(calls), served=len(served), misses=sum(r[4] == -1 for r in rows))
