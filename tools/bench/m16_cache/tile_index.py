"""Replay the two tile hash sizes on the M16 slot recorder's fixed upload order."""
import argparse
import json
from pathlib import Path
import struct

from compare import require, step_records

BASE = 0x25C10000
CAPACITY = 3584
STRIDE = 128


def trial(sections, symbols):
    """Select half the heads in an isolated copy. Keep all addresses fixed."""
    from hashlib import sha256

    base, data = sections[".lw"]
    require(base == 0x259000 and sha256(data).hexdigest() ==
            "2ae5285d6891bab97213ced305804e06072bcd7c69b9bc6fb83ea45a3d2b5d9b",
            "Unexpected M16 low RAM image")
    expected = {"_sat_gfx_init": (0x28f020, 660), "_sat_tc_init": (0x60a3900, 210),
                "_tc_head": (0x60cf200, 16384), "_tc_slots": (0x60d3200, 28672),
                "_tc_neg": (0x2f9bc0, 4096)}
    require(sorted((k, (a, n)) for k, a, n, *_ in symbols if k in expected) ==
            sorted(expected.items()), "Unexpected M16 tile layout")
    # The sole PC-relative word load at 0x28f094 supplies argument eight.
    offset = 0x28f1e0 - base
    result = data[:offset] + bytes.fromhex("1000") + data[offset + 2:]
    require(sha256(result).hexdigest() ==
            "b5d0497e54b245058a71724f30f6c79c0217117464a51f67c6f0572b960b5fff",
            "Unexpected experimental image")
    return offset, data[offset:offset + 2], result[offset:offset + 2]


class Index:
    def __init__(self, heads):
        self.mask = heads - 1
        self.chains = [[] for _ in range(heads)]

    def chain(self, key):
        return self.chains[(key ^ (key >> 10)) & self.mask]

    def probes(self, key, slot):
        chain = self.chain(key)
        return len(chain) if slot is None else chain.index(slot) + 1

    def replace(self, slot, old, key):
        cost = 0
        if old is not None:
            chain = self.chain(old)
            cost = chain.index(slot) + 1
            del chain[cost - 1]
        self.chain(key).insert(0, slot)
        return cost


def events(raw):
    require(raw and len(raw) % 4 == 0, "Truncated tile log")
    words = (w for w, in struct.iter_unpack("<I", raw))
    field = 1
    for w in words:
        if w == 0xffffffff:
            field += 1
            continue
        if w < 0x80000000:
            yield field, "look", w & 0xffffff, w >> 24
            continue
        require(w in range(0xf0000000, 0xf9000000, 0x1000000), "Unknown tile event")
        kind = ("look", "init", "frame", "commit", "abandon", "put", "fetch",
                "negative_reset", "inline")[(w >> 24) - 240]
        a = next(words, None) if kind in ("look", "init", "put", "fetch", "inline") else 0
        b = next(words, None) if kind in ("look", "init", "inline") else 0
        require(a is not None and b is not None, "Truncated tile event")
        yield field, kind, a, b
    yield field, "end", 0, 0


def replay(raw, start, stop):
    require(1 <= start < stop, "Empty interval")
    indexes = Index(8192), Index(4096)
    keys = [None] * CAPACITY
    slots = {}
    inline = slow = extra_calls = uploads = 0
    visits, unlink = [0, 0], [0, 0]
    pending = fetched = None
    for field, op, key, arg in events(raw):
        timed = start <= field < stop
        if op == "end":
            require(field >= stop, "Missing final field")
        elif op == "init":
            require((key, arg) == (BASE, CAPACITY), "Unexpected tile pool")
            indexes = Index(8192), Index(4096)
            keys = [None] * CAPACITY
            slots.clear()
            pending = fetched = None
        elif op in ("look", "inline"):
            slot = slots.get(key)
            pending = key if slot is None else None
            fetched = None
            a, b = (idx.probes(key, slot) for idx in indexes)
            require(b >= a, "Merged chain lost an entry")
            if op == "inline":
                require(slot == arg and a == 1, "Recorded inline hit is not the original head")
            if timed:
                if op == "inline":
                    inline += 1
                    extra_calls += int(b > 1)
                    # The caller tests the head, then tc_find restarts there on failure.
                    visits[0] += 1
                    visits[1] += 1 + (b if b > 1 else 0)
                else:
                    slow += 1
                    # tc_find also serves prefetch. Count only probes inside that routine.
                    visits[0] += a
                    visits[1] += b
        elif op == "fetch":
            require(pending == key, "Unmatched fetch")
            fetched = key
        elif op == "put":
            require(fetched is not None and pending == fetched, "Unmatched upload")
            slot, remainder = divmod(key - BASE, STRIDE)
            require(0 <= slot < CAPACITY and not remainder, "Invalid physical slot")
            old = keys[slot]
            if old is not None:
                del slots[old]
            for i, idx in enumerate(indexes):
                cost = idx.replace(slot, old, fetched)
                if timed:
                    unlink[i] += cost
            keys[slot] = fetched
            slots[fetched] = slot
            uploads += int(timed)
            pending = fetched = None
    require(inline + slow > 0, "No recorded lookups in window")
    return dict(inline_hits=inline, find_calls=slow, uploads=uploads,
                added_find_calls=extra_calls, probes_8192=visits[0], probes_4096=visits[1],
                unlink_8192=unlink[0], unlink_4096=unlink[1])


def report(read, last):
    require(last in (3600, 4000, 4100), "Unknown recording length")
    fields, _ = step_records(read("step.tsv"), last)
    return replay(read("slots.bin"), fields[5], fields[min(last, 4000)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--last", type=int, default=4000)
    args = parser.parse_args()
    print(json.dumps(report(lambda n: (args.directory / n).read_bytes(), args.last), indent=2))
