"""MVC1336 passive ROMD probe for the linked MVC1313 trial only.

A match describes bytes visible at a sampled boundary. It says nothing
about cache coherence on hardware or how much time a bypass would save.
"""
import csv
import struct
from dataclasses import dataclass

from fill_replay import overlay_stamp
import loader_window

SCRATCH = 0x60E3000
RING = 0x27FA000
ENTRY, PARTIAL, DIRECT = 0x6023ABC, 0x602396C, 0x6023E02


@dataclass(frozen=True)
class Request:
    entry: int
    read: int
    ack: int
    sector: int
    offset: int
    length: int
    pending: int
    written: int
    repeat: bool
    intact: bool


def _loader(lines):
    # Validate the final return too, even if it shares the last field.
    trace = list(lines)
    rows = list(csv.DictReader(trace, delimiter=" "))
    if not rows or (rows[-1]["state"] != "end" and
                    (rows[-1]["state"], rows[-1]["op"]) != ("begin", "5")):
        raise ValueError("incomplete loader trace")
    # audit() stops before its exclusive field. This sentinel is never
    # processed as a call and never supplies timing or ownership evidence.
    stop = int(rows[-1]["field"]) + 1
    loader_window.audit([*trace, f"{stop} 232 begin 0 0 0 0 0 - 0"], 0, stop)
    previous = -1
    for row in rows:
        now = overlay_stamp(int(row["field"]), int(row["line"]))
        if now < previous:
            raise ValueError("loader clock reversed")
        row["time"] = previous = now
    return rows


def _overlap(row):
    if row["state"] != "begin" or row["op"] not in ("1", "4"):
        return False
    dst = int(row["arg"]) & 0x1fffffff
    return dst < SCRATCH + 2048 and dst + int(row["sectors"]) * 2048 > SCRATCH


def audit(data, calls, loader, *, program, romd):
    """Join the exact active master fills to complete slave requests.

    Pass scratch1336.bin, replay(validate=True) fills, loader636.tsv
    lines with header, the original program and the unpacked ROMD.BIN.
    """
    rows = _loader(loader)
    pos = index = 0
    held = None
    result = []

    def words(n):
        nonlocal pos
        if pos + n > len(data):
            raise ValueError("short probe payload")
        values = struct.unpack_from(f"<{n//4}I", data, pos)
        pos += n
        return struct.pack(f">{n//4}I", *values)

    def sample(expected):
        nonlocal pos
        if pos + 48 > len(data):
            raise ValueError("missing probe record")
        header = struct.unpack_from("<12I", data, pos)
        pos += 48
        if header[2:6] != (expected, 0x2000 | sector, dst, offset << 16 | n):
            raise ValueError("wrong ROMD boundary or fill descriptor")
        return overlay_stamp(*header[:2]), header, words(2048), words(2048)

    for field, _, page, g, slot, n in calls:
        sector = page * 3 + g // 32
        dst = RING + slot * 1024
        offset = g % 32 * 64
        if (page < 0 or sector >= 8192 or g not in (0, 16, 32, 48) or
                n not in (1024, 2048) or offset + n > 2048 or
                slot < 0 or slot * 1024 + n > 24576):
            raise ValueError("invalid master fill")
        entry, header, before, alias = sample(ENTRY)
        ack, _, after, other = sample(PARTIAL if n == 1024 else DIRECT)
        if entry // 263 < field or ack < entry or (result and entry < result[-1].ack):
            raise ValueError("request clock reversed")
        while index < len(rows) and rows[index]["time"] < entry:
            if result and rows[index]["name"] == "ROMD.BIN":
                raise ValueError("missing active ROMD sample")
            if _overlap(rows[index]):
                held = None
            index += 1
        while index < len(rows) and rows[index]["name"] != "ROMD.BIN":
            if _overlap(rows[index]):
                raise ValueError("scratch write during suspension")
            index += 1
        block = rows[index:index+8]
        if (len(block) != 8 or block[-1]["time"] > ack or
                [r["op"] for r in block] != list("00331122") or
                block[0]["state"] != "begin" or int(block[1]["result"]) != len(romd) or
                int(block[2]["arg"]) != sector or int(block[3]["result"]) != sector or
                int(block[4]["arg"]) != (SCRATCH if n == 1024 else dst | 0x20000000) or
                int(block[4]["sectors"]) != 1 or int(block[5]["result"]) != 2048 or
                int(block[7]["result"]) != 0):
            raise ValueError("unverified ROMD transaction")
        index += 8
        if index < len(rows) and rows[index]["time"] < ack:
            raise ValueError("intervening loader call")
        source = page * 4096 + g * 64
        full = romd[sector*2048:sector*2048+2048]
        payload = words(n)
        if (len(full) != 2048 or payload != full[offset:offset+n] or
                payload != program[source:source+n]):
            raise ValueError("wrong delivered data")
        repeat = held == sector
        if held is not None and before != romd[held*2048:held*2048+2048]:
            held = None
        if alias != before:
            held = None
        intact = held == sector
        result.append(Request(entry, block[4]["time"], ack, sector, offset, n,
                              header[11] >> 24, header[8], repeat, intact))
        if n == 1024:
            if after != full:
                raise ValueError("partial read did not populate scratch")
            held = sector if other == full else None
        elif after != before or other != alias:
            held = None
    if any(row["name"] == "ROMD.BIN" for row in rows[index:]):
        raise ValueError("missing last ROMD sample")
    if not result or pos != len(data):
        raise ValueError("empty or unmatched probe records")
    return result
